"""Policy: hard blocks, irreversible masking, per-dossier overrides."""

from __future__ import annotations

import dataclasses
import textwrap

import httpx
import pytest

from lichina.app import create_app
from lichina.detectors import build_pipeline
from lichina.policy import Policy, PolicyResolver, PolicyViolation
from lichina.proxy import tokenize_payload

from .helpers import card


def test_policy_rejects_unknown_mode() -> None:
    with pytest.raises(ValueError):
        Policy(mode="hashish")


def test_only_limits_scope() -> None:
    p = Policy(mode="mask", only=frozenset({"CRD"}))
    assert p.applies_to("CRD")
    assert not p.applies_to("PER")
    assert p.mode_for("CRD") == "mask"
    assert p.mode_for("PER") == "token"


def test_deny_raises() -> None:
    with pytest.raises(PolicyViolation) as exc:
        Policy(deny=frozenset({"PSP"})).check(["PSP", "PER"])
    assert exc.value.kinds == ["PSP"]


def test_resolver_falls_back_to_default() -> None:
    resolver = PolicyResolver(Policy(), {"a": Policy(mode="mask")})
    assert resolver.for_dossier("a").mode == "mask"
    assert resolver.for_dossier("b").mode == "token"


def test_denied_request_does_not_touch_vault(app) -> None:
    pipeline = build_pipeline()
    from lichina.crypto import load_master_key
    from lichina.tokenizer import Tokenizer

    tokenizer = Tokenizer(load_master_key(app.state.config.master_key_b64), app.state.vault)
    policy = Policy(deny=frozenset({"PER"}))
    body = {"messages": [{"role": "user", "content": "Клиент Петров Иван Сергеевич"}]}
    before = app.state.vault.count("dossier-a")
    with pytest.raises(PolicyViolation):
        tokenize_payload(body, "dossier-a", pipeline, tokenizer, policy)
    assert app.state.vault.count("dossier-a") == before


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


def _client(cfg, upstream, policy_file):
    app = create_app(
        dataclasses.replace(cfg, policy_path=policy_file),
        transport=httpx.ASGITransport(app=upstream),
    )
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://gw"), app


async def test_blocked_kind_returns_422(cfg, upstream, captured, policy_file) -> None:
    client, _ = _client(cfg, upstream, policy_file)
    async with client:
        r = await client.post(
            "/v1/chat/completions",
            json={"messages": [{"role": "user", "content": "Паспорт 45 10 № 123456"}]},
            headers={"Authorization": "Bearer tok-a"},
        )
    assert r.status_code == 422
    assert r.json()["detail"]["blocked_kinds"] == ["PSP"]
    assert captured == []  # nothing left the building


async def test_mask_mode_is_irreversible(cfg, upstream, captured, policy_file) -> None:
    number = card()
    client, _ = _client(cfg, upstream, policy_file)
    async with client:
        r = await client.post(
            "/v1/chat/completions",
            json={"messages": [{"role": "user", "content": f"карта {number}"}]},
            headers={"Authorization": "Bearer tok-b"},
        )
    assert r.status_code == 200
    sent = captured[-1]["messages"][-1]["content"]
    assert number not in sent
    assert "CRD_████████" in sent
    answer = r.json()["choices"][0]["message"]["content"]
    assert number not in answer
    assert "████" in answer


def test_reload_picks_up_changes(tmp_path) -> None:
    path = tmp_path / "policy.yaml"
    path.write_text("default:\n  mode: token\n", encoding="utf-8")
    resolver = PolicyResolver.from_file(path)
    assert resolver.default.mode == "token"

    path.write_text("default:\n  mode: mask\n  deny: [PSP]\n", encoding="utf-8")
    assert resolver.reload_if_changed() is True
    assert resolver.default.mode == "mask"
    assert resolver.default.deny == frozenset({"PSP"})
    assert resolver.reload_if_changed() is False  # nothing changed since


def test_describe_is_json_ready(tmp_path) -> None:
    path = tmp_path / "policy.yaml"
    path.write_text("default:\n  mode: token\ndossiers:\n  a:\n    mode: mask\n", encoding="utf-8")
    described = PolicyResolver.from_file(path).describe()
    assert described["default"]["mode"] == "token"
    assert described["dossiers"]["a"]["mode"] == "mask"
    assert described["dossiers"]["a"]["deny"] == []


async def test_admin_policy_endpoints(cfg, upstream, captured, policy_file) -> None:
    client, app = _client(cfg, upstream, policy_file)
    app.state.config.admin_token = "admin-secret"
    async with client:
        unauthorized = await client.get("/admin/policies")
        assert unauthorized.status_code == 401

        r = await client.get("/admin/policies", headers={"Authorization": "Bearer admin-secret"})
        assert r.status_code == 200
        body = r.json()
        assert body["default"]["deny"] == ["PSP"]
        assert body["dossiers"]["dossier-b"]["mode"] == "mask"

        import pathlib

        pathlib.Path(policy_file).write_text("default:\n  mode: mask\n", encoding="utf-8")
        reloaded = await client.post(
            "/admin/reload", headers={"Authorization": "Bearer admin-secret"}
        )
        assert reloaded.json() == {"reloaded": True}
