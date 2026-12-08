"""Measure added latency: client -> Lichina -> in-process upstream.

Run: python scripts/bench.py [--n 200]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from lichina.app import create_app  # noqa: E402
from lichina.config import Config  # noqa: E402
from lichina.crypto import generate_key  # noqa: E402

FILLER = (
    "Просим проанализировать обращение клиента и подготовить ответ. "
    "История взаимодействия нейтральная, жалоб нет, оплата в срок. "
)


def make_prompt(size: int = 2000) -> str:
    base = (
        "Клиент Петров Иван Сергеевич, ИНН 7707083893, тел. +7 (495) 565-32-72, "
        "email petrov@example.com, карта 4276 1234 5678 9012. "
    )
    body = base
    while len(body) < size:
        body += FILLER
    return body[:size]


def upstream_app() -> FastAPI:
    app = FastAPI()

    @app.post("/v1/chat/completions")
    async def chat(request: Request):
        await request.json()
        return JSONResponse(
            {"choices": [{"index": 0, "message": {"role": "assistant", "content": "ok"}}]}
        )

    return app


async def run(n: int, enable_ner: bool = False) -> int:
    cfg = Config(
        upstream_url="http://upstream/v1",
        upstream_api_key="sk-test",
        auth={"t": "d"},
        master_key_b64=generate_key(),
        db_path=str(Path(tempfile.mkdtemp()) / "v.db"),
        enable_ner=enable_ner,
    )
    app = create_app(cfg, transport=httpx.ASGITransport(app=upstream_app()))
    prompt = make_prompt(2000)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://gw") as client:
        for _ in range(10):  # warm-up
            await client.post(
                "/v1/chat/completions",
                json={"model": "m", "messages": [{"role": "user", "content": prompt}]},
                headers={"Authorization": "Bearer t"},
            )
        samples: list[float] = []
        for _ in range(n):
            started = time.perf_counter()
            r = await client.post(
                "/v1/chat/completions",
                json={"model": "m", "messages": [{"role": "user", "content": prompt}]},
                headers={"Authorization": "Bearer t"},
            )
            samples.append((time.perf_counter() - started) * 1000)
            assert r.status_code == 200

    samples.sort()
    p50 = statistics.median(samples)
    p95 = samples[int(len(samples) * 0.95) - 1]
    p99 = samples[int(len(samples) * 0.99) - 1]
    print(
        json.dumps(
            {
                "n": n,
                "ner": enable_ner,
                "p50_ms": round(p50, 2),
                "p95_ms": round(p95, 2),
                "p99_ms": round(p99, 2),
            },
            ensure_ascii=False,
        )
    )
    return 0 if p95 <= 150 else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=200)
    parser.add_argument("--ner", action="store_true", help="enable the Natasha adapter")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args.n, args.ner)))
