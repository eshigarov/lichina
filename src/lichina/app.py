"""FastAPI application: OpenAI-compatible endpoint with pseudonymization."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse

from .audit import Record
from .capture import Capture
from .config import Config
from .crypto import KeyRing, load_keys, load_master_key
from .detectors import build_pipeline
from .detokenize import Detokenizer, tidy
from .metrics import METRICS
from .policy import PolicyResolver, PolicyViolation
from .proxy import (
    detokenize_payload,
    tokenize_embeddings,
    tokenize_payload,
    tokenize_responses,
)
from .streaming import StreamRestorer
from .tokenizer import Tokenizer
from .vault import open_vault

log = logging.getLogger("lichina")
_HOP_HEADERS = {"host", "content-length", "authorization", "accept-encoding", "connection"}


def create_app(config: Config, transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    vault = open_vault(
        config.db_path,
        KeyRing(load_keys(config.master_key_b64, config.old_keys_b64)),
        config.ttl_seconds,
    )
    tokenizer = Tokenizer(load_master_key(config.token_key_b64 or config.master_key_b64), vault)
    detok = Detokenizer(vault)
    pipeline = build_pipeline(config.dictionary, config.enable_ner)
    capture = Capture(config.capture_path) if config.capture_path else None
    policies = (
        PolicyResolver.from_file(config.policy_path)
        if config.policy_path
        else PolicyResolver.empty()
    )

    client = httpx.AsyncClient(
        transport=transport, timeout=config.request_timeout, follow_redirects=False
    )

    async def _purge_loop() -> None:
        while True:
            await asyncio.sleep(config.purge_interval)
            removed = vault.purge_expired()
            if removed:
                log.info("vault purge: %d expired entries removed", removed)

    async def _policy_loop() -> None:
        while True:
            await asyncio.sleep(5)
            if policies.reload_if_changed():
                log.info("policy hot-reloaded")

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        vault.purge_expired()
        tasks = [asyncio.create_task(_policy_loop())]
        if config.ttl_seconds:
            tasks.append(asyncio.create_task(_purge_loop()))
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            for task in tasks:
                with contextlib.suppress(asyncio.CancelledError):
                    await task
            await client.aclose()
            vault.close()

    app = FastAPI(title="Lichina", version="0.1.0", lifespan=lifespan)
    app.state.config = config
    app.state.vault = vault

    def _auth(authorization: str | None) -> str:
        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(status_code=401, detail="missing bearer token")
        token = authorization.split(" ", 1)[1].strip()
        dossier = config.auth.get(token)
        if dossier is None:
            raise HTTPException(status_code=401, detail="unknown token")
        return dossier

    def _dossier(authorization: str | None, header_dossier: str | None) -> str:
        bound = _auth(authorization)
        if header_dossier and header_dossier != bound:
            raise HTTPException(status_code=403, detail="dossier does not belong to this token")
        return bound

    def _upstream_headers(request: Request) -> dict[str, str]:
        headers = {k: v for k, v in request.headers.items() if k.lower() not in _HOP_HEADERS}
        headers["content-type"] = "application/json"
        if config.upstream_api_key:
            headers["authorization"] = f"Bearer {config.upstream_api_key}"
        return headers

    def _require_admin(authorization: str | None) -> None:
        if not config.admin_token:
            raise HTTPException(status_code=404, detail="admin API disabled")
        if not authorization or authorization.lower() != f"bearer {config.admin_token}".lower():
            raise HTTPException(status_code=401, detail="admin token required")

    @app.delete("/admin/dossiers/{dossier}")
    async def delete_dossier(
        dossier: str, authorization: str | None = Header(default=None)
    ) -> dict[str, int]:
        _require_admin(authorization)
        return {"deleted": vault.drop_dossier(dossier)}

    @app.get("/admin/policies")
    async def list_policies(authorization: str | None = Header(default=None)) -> dict:
        _require_admin(authorization)
        policies.reload_if_changed()
        return policies.describe()

    @app.post("/admin/reload")
    async def reload_policies(authorization: str | None = Header(default=None)) -> dict:
        _require_admin(authorization)
        return {"reloaded": policies.reload_if_changed()}

    @app.post("/api/mask")
    async def api_mask(
        request: Request,
        authorization: str | None = Header(default=None),
        x_dossier_id: str | None = Header(default=None),
    ) -> dict[str, Any]:
        dossier = _dossier(authorization, x_dossier_id)
        payload = await request.json()
        text = payload.get("text", "")
        if not isinstance(text, str):
            raise HTTPException(status_code=400, detail="text must be a string")
        policy = policies.for_dossier(dossier)
        findings = await asyncio.to_thread(pipeline.run, text)
        try:
            policy.check([f.kind for f in findings])
        except PolicyViolation as exc:
            METRICS.observe_blocked("api", exc.kinds)
            raise HTTPException(status_code=422, detail={"blocked_kinds": exc.kinds}) from None
        masked = await asyncio.to_thread(
            tokenizer.tokenize_text, text, dossier, findings, policy.mode_for
        )
        counts: dict[str, int] = {}
        for finding in findings:
            counts[finding.kind] = counts.get(finding.kind, 0) + 1
        return {"masked": masked, "entities": counts, "dossier": dossier}

    @app.post("/api/restore")
    async def api_restore(
        request: Request,
        authorization: str | None = Header(default=None),
        x_dossier_id: str | None = Header(default=None),
    ) -> dict[str, str]:
        dossier = _dossier(authorization, x_dossier_id)
        payload = await request.json()
        text = payload.get("text", "")
        if not isinstance(text, str):
            raise HTTPException(status_code=400, detail="text must be a string")
        restored = await asyncio.to_thread(detok.restore, text, dossier)
        return {"text": restored}

    @app.get("/metrics", response_class=PlainTextResponse)
    async def metrics() -> PlainTextResponse:
        return PlainTextResponse(METRICS.render())

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/v1/models")
    async def models() -> JSONResponse:
        if not config.upstream_api_key:
            return JSONResponse({"object": "list", "data": []})
        r = await client.get(
            f"{config.upstream_url}/models",
            headers={"authorization": f"Bearer {config.upstream_api_key}"},
        )
        return JSONResponse(r.json(), status_code=r.status_code)

    @app.post("/v1/responses")
    async def responses_endpoint(
        request: Request,
        authorization: str | None = Header(default=None),
        x_dossier_id: str | None = Header(default=None),
        x_reidentify_response: str | None = Header(default="true"),
    ) -> Any:
        dossier = _dossier(authorization, x_dossier_id)
        try:
            payload = await request.json()
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="invalid json") from None

        endpoint_name = "responses"
        try:
            body, kinds = await asyncio.to_thread(
                tokenize_responses,
                payload,
                dossier,
                pipeline,
                tokenizer,
                policies.for_dossier(dossier),
            )
        except PolicyViolation as exc:
            METRICS.observe_blocked(endpoint_name, exc.kinds)
            raise HTTPException(status_code=422, detail={"blocked_kinds": exc.kinds}) from None
        rec = Record(dossier=dossier, direction="out", kinds=kinds)
        url = f"{config.upstream_url}/responses"
        headers = _upstream_headers(request)
        proof_mode = str(x_reidentify_response).lower() in {"false", "0", "no"}

        if not body.get("stream"):
            try:
                r = await client.post(url, json=body, headers=headers)
            except httpx.HTTPError as exc:
                rec.extra["error"] = type(exc).__name__
                rec.emit("error")
                raise HTTPException(status_code=502, detail=f"upstream error: {exc}") from None
            rec.extra["status"] = r.status_code
            rec.emit()
            METRICS.observe(
                endpoint_name,
                dossier,
                r.status_code,
                time.perf_counter() - rec.started,
                dict(kinds),
            )
            data = r.json()
            if not proof_mode:
                data = detokenize_payload(data, dossier, detok)
            return JSONResponse(data, status_code=r.status_code)

        async def responses_stream():
            restorer = StreamRestorer(detok, dossier, config.max_hold)
            try:
                async with client.stream("POST", url, json=body, headers=headers) as resp:
                    if resp.status_code >= 400:
                        raw = await resp.aread()
                        yield f"data: {raw.decode('utf-8', 'replace')}\n\n".encode()
                        return
                    async for line in resp.aiter_lines():
                        if not line or not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if data_str == "[DONE]":
                            yield b"data: [DONE]\n\n"
                            continue
                        try:
                            chunk = json.loads(data_str)
                        except json.JSONDecodeError:
                            yield (line + "\n\n").encode()
                            continue
                        if proof_mode:
                            yield _sse(chunk)
                            continue
                        if chunk.get("type") == "response.completed":
                            tail = restorer.flush()
                            if tail:
                                yield _sse({"type": "response.output_text.delta", "delta": tail})
                        yield _sse(_restore_responses_chunk(chunk, dossier, detok, restorer))
                rec.extra["status"] = resp.status_code
                rec.emit()
                METRICS.observe(
                    endpoint_name,
                    dossier,
                    resp.status_code,
                    time.perf_counter() - rec.started,
                    dict(kinds),
                )
            except httpx.HTTPError as exc:
                rec.extra["error"] = type(exc).__name__
                rec.emit("error")
                yield _sse({"error": {"message": "upstream error", "type": type(exc).__name__}})

        return StreamingResponse(responses_stream(), media_type="text/event-stream")

    @app.post("/v1/embeddings")
    async def embeddings_endpoint(
        request: Request,
        authorization: str | None = Header(default=None),
        x_dossier_id: str | None = Header(default=None),
    ) -> Any:
        dossier = _dossier(authorization, x_dossier_id)
        try:
            payload = await request.json()
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="invalid json") from None

        endpoint_name = "embeddings"
        try:
            body, kinds = await asyncio.to_thread(
                tokenize_embeddings,
                payload,
                dossier,
                pipeline,
                tokenizer,
                policies.for_dossier(dossier),
            )
        except PolicyViolation as exc:
            METRICS.observe_blocked(endpoint_name, exc.kinds)
            raise HTTPException(status_code=422, detail={"blocked_kinds": exc.kinds}) from None
        rec = Record(dossier=dossier, direction="out", kinds=kinds)
        try:
            r = await client.post(
                f"{config.upstream_url}/embeddings", json=body, headers=_upstream_headers(request)
            )
        except httpx.HTTPError as exc:
            rec.extra["error"] = type(exc).__name__
            rec.emit("error")
            raise HTTPException(status_code=502, detail=f"upstream error: {exc}") from None
        rec.extra["status"] = r.status_code
        rec.emit()
        METRICS.observe(
            endpoint_name, dossier, r.status_code, time.perf_counter() - rec.started, dict(kinds)
        )
        # Vectors carry no text, so nothing to restore.
        return JSONResponse(r.json(), status_code=r.status_code)

    @app.post("/v1/chat/completions")
    async def chat(
        request: Request,
        authorization: str | None = Header(default=None),
        x_dossier_id: str | None = Header(default=None),
        x_reidentify_response: str | None = Header(default="true"),
    ) -> Any:
        dossier = _dossier(authorization, x_dossier_id)
        try:
            payload = await request.json()
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="invalid json") from None

        endpoint_name = "chat"
        try:
            body, kinds = await asyncio.to_thread(
                tokenize_payload,
                payload,
                dossier,
                pipeline,
                tokenizer,
                policies.for_dossier(dossier),
            )
        except PolicyViolation as exc:
            METRICS.observe_blocked(endpoint_name, exc.kinds)
            raise HTTPException(status_code=422, detail={"blocked_kinds": exc.kinds}) from None
        rec = Record(dossier=dossier, direction="out", kinds=kinds)

        if capture is not None:
            masked = "\n---\n".join(
                m.get("content", "")
                for m in body.get("messages", [])
                if isinstance(m, dict) and isinstance(m.get("content"), str)
            )
            capture.write(dossier, masked, dict(kinds))

        url = f"{config.upstream_url}/chat/completions"
        headers = _upstream_headers(request)
        proof_mode = str(x_reidentify_response).lower() in {"false", "0", "no"}

        if not body.get("stream"):
            try:
                r = await client.post(url, json=body, headers=headers)
            except httpx.HTTPError as exc:
                rec.extra["error"] = type(exc).__name__
                rec.emit("error")
                raise HTTPException(status_code=502, detail=f"upstream error: {exc}") from None
            rec.extra["status"] = r.status_code
            rec.emit()
            METRICS.observe(
                endpoint_name,
                dossier,
                r.status_code,
                time.perf_counter() - rec.started,
                dict(kinds),
            )
            data: dict[str, Any] = r.json()
            if not proof_mode:
                data = await asyncio.to_thread(detokenize_payload, data, dossier, detok)
                for choice in data.get("choices", []):
                    msg = choice.get("message") or {}
                    if isinstance(msg.get("content"), str):
                        msg["content"] = tidy(msg["content"])
            return JSONResponse(data, status_code=r.status_code)

        async def event_stream():
            restorer = StreamRestorer(detok, dossier, config.max_hold)
            try:
                async with client.stream("POST", url, json=body, headers=headers) as resp:
                    if resp.status_code >= 400:
                        raw = await resp.aread()
                        yield f"data: {raw.decode('utf-8', 'replace')}\n\n".encode()
                        return
                    async for line in resp.aiter_lines():
                        if not line:
                            continue
                        if not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if data_str == "[DONE]":
                            tail = restorer.flush() if not proof_mode else ""
                            if tail:
                                yield _sse({"choices": [{"delta": {"content": tail}}]})
                            yield b"data: [DONE]\n\n"
                            continue
                        try:
                            chunk = json.loads(data_str)
                        except json.JSONDecodeError:
                            yield (line + "\n\n").encode()
                            continue
                        if not proof_mode:
                            chunk = await asyncio.to_thread(
                                _restore_chunk, chunk, dossier, detok, restorer
                            )
                        yield _sse(chunk)
                rec.extra["status"] = resp.status_code
                rec.emit()
                METRICS.observe(
                    endpoint_name,
                    dossier,
                    resp.status_code,
                    time.perf_counter() - rec.started,
                    dict(kinds),
                )
            except httpx.HTTPError as exc:
                rec.extra["error"] = type(exc).__name__
                rec.emit("error")
                yield _sse({"error": {"message": "upstream error", "type": type(exc).__name__}})

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    return app


def _restore_chunk(
    chunk: dict[str, Any], dossier: str, detok: Detokenizer, restorer: StreamRestorer
) -> dict[str, Any]:
    for choice in chunk.get("choices", []):
        delta = choice.get("delta") or {}
        if isinstance(delta.get("content"), str):
            piece = restorer.feed(delta["content"])
            if piece:
                delta["content"] = piece
            else:
                delta.pop("content", None)
        if isinstance(delta.get("reasoning_content"), str):
            delta["reasoning_content"] = detok.restore(delta["reasoning_content"], dossier)
        for call in delta.get("tool_calls") or []:
            fn = call.get("function") or {}
            if isinstance(fn.get("arguments"), str):
                fn["arguments"] = detok.restore(fn["arguments"], dossier)
        if isinstance(choice.get("message"), dict):
            choice["message"] = detokenize_payload(choice["message"], dossier, detok)
    return chunk


def _restore_responses_chunk(
    chunk: dict[str, Any], dossier: str, detok: Detokenizer, restorer: StreamRestorer
) -> dict[str, Any]:
    """Responses API streams text in delta events, tools in argument deltas."""
    if chunk.get("type") == "response.output_text.delta" and isinstance(chunk.get("delta"), str):
        piece = restorer.feed(chunk["delta"])
        chunk["delta"] = piece
        return chunk
    for key in ("delta", "text", "arguments", "content", "output_text"):
        value = chunk.get(key)
        if isinstance(value, str):
            chunk[key] = detok.restore(value, dossier)
    return chunk


def _sse(obj: dict[str, Any]) -> bytes:
    return ("data: " + json.dumps(obj, ensure_ascii=False) + "\n\n").encode()
