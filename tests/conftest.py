from __future__ import annotations

import json
import textwrap

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

from lichina.app import create_app
from lichina.config import Config
from lichina.crypto import generate_key


@pytest.fixture
def cfg(tmp_path):
    return Config(
        upstream_url="http://upstream/v1",
        upstream_api_key="sk-test",
        auth={"tok-a": "dossier-a", "tok-b": "dossier-b"},
        master_key_b64=generate_key(),
        db_path=str(tmp_path / "vault.db"),
        max_hold=24,
    )


@pytest.fixture
def captured() -> list[dict]:
    return []


@pytest.fixture
def upstream(captured):
    app = FastAPI()

    @app.post("/v1/chat/completions")
    async def chat(request: Request):
        body = await request.json()
        captured.append(body)
        last = body["messages"][-1]["content"]
        reply = f"Вопрос принят: {last}. Подтверждаю."
        if body.get("stream"):

            async def gen():
                for i in range(0, len(reply), 3):
                    chunk = {"choices": [{"index": 0, "delta": {"content": reply[i : i + 3]}}]}
                    yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n".encode()
                yield b"data: [DONE]\n\n"

            return StreamingResponse(gen(), media_type="text/event-stream")
        return JSONResponse(
            {
                "id": "chatcmpl-1",
                "object": "chat.completion",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": reply},
                        "finish_reason": "stop",
                    }
                ],
            }
        )

    @app.post("/v1/responses")
    async def responses(request: Request):
        body = await request.json()
        captured.append(body)
        raw = body.get("input")
        text = raw if isinstance(raw, str) else str(raw)
        reply = f"Echo: {text}"
        if body.get("stream"):

            async def gen():
                created = {"type": "response.created", "response": {"id": "resp_1"}}
                yield f"data: {json.dumps(created)}\n\n".encode()
                for i in range(0, len(reply), 4):
                    ev = {"type": "response.output_text.delta", "delta": reply[i : i + 4]}
                    yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n".encode()
                done = {"type": "response.completed", "response": {"id": "resp_1"}}
                yield f"data: {json.dumps(done)}\n\n".encode()

            return StreamingResponse(gen(), media_type="text/event-stream")
        return JSONResponse(
            {
                "id": "resp_1",
                "object": "response",
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": reply}],
                    }
                ],
            }
        )

    @app.post("/v1/embeddings")
    async def embeddings(request: Request):
        body = await request.json()
        captured.append(body)
        value = body.get("input")
        n = len(value) if isinstance(value, list) else 1
        return JSONResponse(
            {
                "object": "list",
                "data": [
                    {"object": "embedding", "index": i, "embedding": [0.1, 0.2, 0.3]}
                    for i in range(n)
                ],
                "model": "text-embedding-3-small",
            }
        )

    return app


@pytest.fixture
def policy_file(tmp_path):
    path = tmp_path / "policy.yaml"
    path.write_text(
        textwrap.dedent(
            """
            default:
              mode: token
              deny: [PSP]
            dossiers:
              dossier-b:
                mode: mask
            """
        ),
        encoding="utf-8",
    )
    return str(path)


@pytest.fixture
def app(cfg, upstream):
    return create_app(cfg, transport=httpx.ASGITransport(app=upstream))


@pytest.fixture
async def client(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://gw") as c:
        yield c
