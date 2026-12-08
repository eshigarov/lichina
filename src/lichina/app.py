"""FastAPI application: OpenAI-compatible endpoint with pseudonymization."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from .audit import Record
from .config import Config
from .crypto import VaultCipher, load_master_key
from .detectors import build_pipeline
from .detokenize import Detokenizer, tidy
from .proxy import detokenize_payload, tokenize_payload
from .streaming import StreamRestorer
from .tokenizer import Tokenizer
from .vault import Vault

log = logging.getLogger("lichina")
_HOP_HEADERS = {"host", "content-length", "authorization", "accept-encoding", "connection"}


def create_app(config: Config, transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    master = load_master_key(config.master_key_b64)
    vault = Vault(config.db_path, VaultCipher(master), config.ttl_seconds)
    tokenizer = Tokenizer(master, vault)
    detok = Detokenizer(vault)
    pipeline = build_pipeline(config.dictionary, config.enable_ner)

    client = httpx.AsyncClient(
        transport=transport, timeout=config.request_timeout, follow_redirects=False
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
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

        body, kinds = tokenize_payload(payload, dossier, pipeline, tokenizer)
        rec = Record(dossier=dossier, direction="out", kinds=kinds)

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
            data: dict[str, Any] = r.json()
            if not proof_mode:
                data = detokenize_payload(data, dossier, detok)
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
                            chunk = _restore_chunk(chunk, dossier, detok, restorer)
                        yield _sse(chunk)
                rec.extra["status"] = resp.status_code
                rec.emit()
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


def _sse(obj: dict[str, Any]) -> bytes:
    return ("data: " + json.dumps(obj, ensure_ascii=False) + "\n\n").encode()
