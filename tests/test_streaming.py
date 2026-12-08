from __future__ import annotations

import json

from .helpers import card


async def _collect(client, text: str) -> str:
    out: list[str] = []
    async with client.stream(
        "POST",
        "/v1/chat/completions",
        json={"model": "m", "stream": True, "messages": [{"role": "user", "content": text}]},
        headers={"Authorization": "Bearer tok-a"},
    ) as r:
        async for line in r.aiter_lines():
            if not line.startswith("data:") or line.strip() == "data: [DONE]":
                continue
            chunk = json.loads(line[5:].strip())
            for choice in chunk.get("choices", []):
                piece = (choice.get("delta") or {}).get("content")
                if piece:
                    out.append(piece)
    return "".join(out)


async def test_stream_split_token(client):
    number = card()
    text = f"карта {number}"
    answer = await _collect(client, text)
    assert number in answer


async def test_stream_no_partial_leak(client):
    number = card()
    answer = await _collect(client, f"карта {number}")
    assert "CRD_" not in answer
    assert "CRD" not in answer
