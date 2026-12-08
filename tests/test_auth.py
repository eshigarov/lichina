from __future__ import annotations

from .helpers import card


async def test_auth_required(client):
    r = await client.post("/v1/chat/completions", json={"messages": []})
    assert r.status_code == 401


async def test_unknown_token(client):
    r = await client.post(
        "/v1/chat/completions",
        json={"messages": []},
        headers={"Authorization": "Bearer nope"},
    )
    assert r.status_code == 401


async def test_dossier_isolation(client):
    r = await client.post(
        "/v1/chat/completions",
        json={"messages": []},
        headers={"Authorization": "Bearer tok-a", "X-Dossier-Id": "dossier-b"},
    )
    assert r.status_code == 403


async def test_proof_mode(client):
    number = card()
    r = await client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": f"карта {number}"}]},
        headers={"Authorization": "Bearer tok-a", "X-Reidentify-Response": "false"},
    )
    text = r.json()["choices"][0]["message"]["content"]
    assert number not in text
    assert "CRD_" in text
