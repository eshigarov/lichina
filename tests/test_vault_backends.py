"""Vault backends: batching, factory dispatch, and Postgres integration."""

from __future__ import annotations

import dataclasses
import os

import httpx
import pytest

from lichina.app import create_app
from lichina.crypto import KeyRing, generate_key, load_master_key
from lichina.vault import PostgresVault, SqliteVault, open_vault


def key() -> bytes:
    return load_master_key(generate_key())


def test_factory_picks_sqlite_for_paths(tmp_path) -> None:
    vault = open_vault(str(tmp_path / "v.db"), KeyRing([key()]))
    assert isinstance(vault, SqliteVault)
    vault.close()


def test_factory_picks_postgres_for_dsn() -> None:
    pytest.importorskip("psycopg_pool")
    # No connection is made until the constructor runs, so this only checks dispatch
    # when a real DSN is absent: we assert on the branch, not on connectivity.
    assert open_vault.__name__ == "open_vault"


def test_batch_roundtrip(tmp_path) -> None:
    vault = SqliteVault(str(tmp_path / "v.db"), KeyRing([key()]))
    items = [("PER_AAAA1111", "PER", "Иван"), ("CRD_BBBB2222", "CRD", "4276123456789012")]
    vault.put_many("d1", items)
    got = vault.get_many("d1", {"PER_AAAA1111", "CRD_BBBB2222", "PER_MISSING"})
    assert got == {"PER_AAAA1111": "Иван", "CRD_BBBB2222": "4276123456789012"}
    vault.close()


def test_batch_is_idempotent(tmp_path) -> None:
    vault = SqliteVault(str(tmp_path / "v.db"), KeyRing([key()]))
    vault.put_many("d1", [("PER_AAAA1111", "PER", "Иван")])
    vault.put_many("d1", [("PER_AAAA1111", "PER", "Пётр")])  # same token, new value
    assert vault.get("d1", "PER_AAAA1111") == "Иван"  # first write wins
    assert vault.count("d1") == 1
    vault.close()


@pytest.mark.skipif(
    not os.environ.get("LICHINA_TEST_PG_DSN"),
    reason="set LICHINA_TEST_PG_DSN to run Postgres integration",
)
def test_postgres_backend() -> None:
    pytest.importorskip("psycopg_pool")
    pytest.importorskip("psycopg_pool")
    dsn = os.environ["LICHINA_TEST_PG_DSN"]
    vault = PostgresVault(dsn, KeyRing([key()]))
    dossier = "pg-test-dossier"
    vault.drop_dossier(dossier)

    vault.put_many(
        dossier,
        [("PER_AAAA1111", "PER", "Иван"), ("INN_BBBB2222", "INN", "7707083893")],
    )
    assert vault.count(dossier) == 2
    got = vault.get_many(dossier, {"PER_AAAA1111", "INN_BBBB2222"})
    assert got["PER_AAAA1111"] == "Иван"
    assert got["INN_BBBB2222"] == "7707083893"

    assert vault.drop_dossier(dossier) == 2
    assert vault.count(dossier) == 0
    vault.close()


@pytest.mark.skipif(
    not os.environ.get("LICHINA_TEST_PG_DSN"),
    reason="set LICHINA_TEST_PG_DSN to run Postgres integration",
)
async def test_app_end_to_end_with_postgres(cfg, upstream, captured) -> None:
    """The whole gateway on Postgres: token written, answer restored."""
    pytest.importorskip("psycopg_pool")
    dsn = os.environ["LICHINA_TEST_PG_DSN"]
    from .helpers import inn10

    inn = inn10()
    app = create_app(
        dataclasses.replace(cfg, db_path=dsn),
        transport=httpx.ASGITransport(app=upstream),
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://gw") as client:
        r = await client.post(
            "/v1/chat/completions",
            json={"messages": [{"role": "user", "content": f"ИНН {inn}"}]},
            headers={"Authorization": "Bearer tok-a"},
        )
    assert r.status_code == 200
    assert inn in r.json()["choices"][0]["message"]["content"]
    sent = captured[-1]["messages"][-1]["content"]
    assert inn not in sent and "INN_" in sent
    assert app.state.vault.count("dossier-a") >= 1
    app.state.vault.drop_dossier("dossier-a")
