"""Responses API: tokenize input, restore text in output and stream deltas."""

from __future__ import annotations

import json

from .helpers import card


async def test_responses_non_stream(client, captured) -> None:
    number = card()
    r = await client.post(
        "/v1/responses",
        json={"model": "m", "input": f"карта {number}"},
        headers={"Authorization": "Bearer tok-a"},
    )
    assert r.status_code == 200
    sent = captured[-1]["input"]
    assert number not in sent
    assert "CRD_" in sent
    body = r.json()
    text = body["output"][0]["content"][0]["text"]
    assert number in text


async def test_responses_message_array(client, captured) -> None:
    number = card()
    r = await client.post(
        "/v1/responses",
        json={
            "model": "m",
            "input": [
                {"role": "user", "content": [{"type": "input_text", "text": f"карта {number}"}]}
            ],
        },
        headers={"Authorization": "Bearer tok-a"},
    )
    assert r.status_code == 200
    sent = json.dumps(captured[-1]["input"], ensure_ascii=False)
    assert number not in sent
    assert "CRD_" in sent


async def test_responses_stream_restores_split_token(client) -> None:
    number = card()
    parts: list[str] = []
    async with client.stream(
        "POST",
        "/v1/responses",
        json={"model": "m", "stream": True, "input": f"карта {number}"},
        headers={"Authorization": "Bearer tok-a"},
    ) as r:
        async for line in r.aiter_lines():
            if not line.startswith("data:"):
                continue
            ev = json.loads(line[5:].strip())
            if ev.get("type") == "response.output_text.delta":
                parts.append(ev["delta"])
    answer = "".join(parts)
    assert number in answer
    assert "CRD_" not in answer
