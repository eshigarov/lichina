"""Embeddings endpoint: text must be tokenized before it leaves."""

from __future__ import annotations

from .helpers import inn10


async def test_embeddings_are_tokenized(client, captured) -> None:
    inn = inn10()
    r = await client.post(
        "/v1/embeddings",
        json={"model": "text-embedding-3-small", "input": f"Договор с ИНН {inn}"},
        headers={"Authorization": "Bearer tok-a"},
    )
    assert r.status_code == 200
    assert len(r.json()["data"]) == 1
    sent = captured[-1]["input"]
    assert inn not in sent
    assert "INN_" in sent


async def test_embeddings_list_input(client, captured) -> None:
    inn = inn10()
    r = await client.post(
        "/v1/embeddings",
        json={"model": "m", "input": [f"ИНН {inn}", "чистый текст"]},
        headers={"Authorization": "Bearer tok-a"},
    )
    assert r.status_code == 200
    assert len(r.json()["data"]) == 2
    first, second = captured[-1]["input"]
    assert inn not in first
    assert "INN_" in first
    assert second == "чистый текст"


async def test_embeddings_require_auth(client) -> None:
    r = await client.post("/v1/embeddings", json={"model": "m", "input": "x"})
    assert r.status_code == 401
