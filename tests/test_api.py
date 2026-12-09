"""Small JSON API for tooling: mask and restore without going through a model."""

from __future__ import annotations

from .helpers import card, inn10


async def test_mask_then_restore(client, captured) -> None:
    inn = inn10()
    text = f"Клиент Петров Иван Сергеевич, ИНН {inn}"
    r = await client.post(
        "/api/mask", json={"text": text}, headers={"Authorization": "Bearer tok-a"}
    )
    assert r.status_code == 200
    body = r.json()
    assert "Петров" not in body["masked"]
    assert inn not in body["masked"]
    assert body["entities"] == {"PER": 1, "INN": 1}
    assert captured == []  # no model call, nothing left the process

    back = await client.post(
        "/api/restore",
        json={"text": body["masked"]},
        headers={"Authorization": "Bearer tok-a"},
    )
    assert back.json()["text"] == text


async def test_mask_respects_dossier_isolation(client) -> None:
    number = card()
    r1 = await client.post(
        "/api/mask", json={"text": f"карта {number}"}, headers={"Authorization": "Bearer tok-a"}
    )
    r2 = await client.post(
        "/api/mask", json={"text": f"карта {number}"}, headers={"Authorization": "Bearer tok-b"}
    )
    assert r1.json()["masked"] != r2.json()["masked"]


async def test_api_requires_auth(client) -> None:
    r = await client.post("/api/mask", json={"text": "x"})
    assert r.status_code == 401


async def test_api_rejects_non_string(client) -> None:
    r = await client.post("/api/mask", json={"text": 42}, headers={"Authorization": "Bearer tok-a"})
    assert r.status_code == 400
