"""Prometheus exposition: requests, entities, policy blocks, no values."""

from __future__ import annotations

import pytest

from lichina.metrics import METRICS

from .helpers import inn10


@pytest.fixture(autouse=True)
def clean_metrics():
    METRICS.reset()
    yield
    METRICS.reset()


async def test_chat_request_is_counted(client) -> None:
    inn = inn10()
    await client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": f"ИНН {inn}"}]},
        headers={"Authorization": "Bearer tok-a"},
    )
    text = (await client.get("/metrics")).text
    assert 'lichina_requests_total{endpoint="chat",dossier="dossier-a",status="200"} 1' in text
    assert 'lichina_entities_total{kind="INN"} 1' in text
    assert "lichina_request_duration_seconds_count" in text


async def test_metrics_never_contain_values(client) -> None:
    inn = inn10()
    await client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": f"ИНН {inn}"}]},
        headers={"Authorization": "Bearer tok-a"},
    )
    text = (await client.get("/metrics")).text
    assert inn not in text


async def test_blocked_request_is_counted(client, cfg, upstream, policy_file) -> None:
    import dataclasses

    import httpx

    from lichina.app import create_app

    app = create_app(
        dataclasses.replace(cfg, policy_path=policy_file),
        transport=httpx.ASGITransport(app=upstream),
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://gw"
    ) as scoped:
        r = await scoped.post(
            "/v1/chat/completions",
            json={"messages": [{"role": "user", "content": "Паспорт 45 10 № 123456"}]},
            headers={"Authorization": "Bearer tok-a"},
        )
        assert r.status_code == 422
        text = (await scoped.get("/metrics")).text
    assert 'lichina_blocked_total{kind="PSP"} 1' in text
    assert 'lichina_requests_total{endpoint="chat"' not in text  # nothing was sent
