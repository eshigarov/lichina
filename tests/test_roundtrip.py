from __future__ import annotations

from .helpers import inn10


async def test_roundtrip_restores(client, captured):
    inn = inn10()
    text = f"Клиент Петров Иван Сергеевич, ИНН {inn}, тел. +7 (495) 565-32-72"
    r = await client.post(
        "/v1/chat/completions",
        json={"model": "m", "messages": [{"role": "user", "content": text}]},
        headers={"Authorization": "Bearer tok-a"},
    )
    assert r.status_code == 200
    answer = r.json()["choices"][0]["message"]["content"]
    assert "Петров Иван Сергеевич" in answer
    assert inn in answer
    assert "+7 (495) 565-32-72" in answer


async def test_no_plaintext_upstream(client, captured):
    inn = inn10()
    text = f"Клиент Петров Иван Сергеевич, ИНН {inn}"
    await client.post(
        "/v1/chat/completions",
        json={"model": "m", "messages": [{"role": "user", "content": text}]},
        headers={"Authorization": "Bearer tok-a"},
    )
    sent = captured[-1]["messages"][-1]["content"]
    assert "Петров" not in sent
    assert inn not in sent
    assert "PER_" in sent and "INN_" in sent


async def test_passthrough_unknown_fields(client, captured):
    await client.post(
        "/v1/chat/completions",
        json={
            "model": "m",
            "messages": [{"role": "user", "content": "привет"}],
            "temperature": 0.3,
            "response_format": {"type": "json_object"},
            "tools": [{"type": "function", "function": {"name": "f"}}],
        },
        headers={"Authorization": "Bearer tok-a"},
    )
    body = captured[-1]
    assert body["temperature"] == 0.3
    assert body["response_format"] == {"type": "json_object"}
    assert body["tools"][0]["function"]["name"] == "f"
