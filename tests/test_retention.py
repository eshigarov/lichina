"""Retention: TTL purge and dossier deletion (right to erasure)."""

from __future__ import annotations

import time

import pytest

from lichina.crypto import VaultCipher, generate_key, load_master_key
from lichina.vault import Vault


@pytest.fixture
def vault(tmp_path, cfg):
    v = Vault(str(tmp_path / "v.db"), VaultCipher(load_master_key(generate_key())), ttl_seconds=1)
    yield v
    v.close()


def test_purge_removes_expired(vault: Vault) -> None:
    vault.put("d1", "PER_AAAA1111", "PER", "Иванов Иван Иванович")
    assert vault.count("d1") == 1
    time.sleep(2.1)  # cutoff is compared in whole seconds
    assert vault.purge_expired() == 1
    assert vault.count("d1") == 0


def test_drop_dossier_removes_only_that_dossier(vault: Vault) -> None:
    vault.put("d1", "PER_AAAA1111", "PER", "Иван")
    vault.put("d2", "PER_BBBB2222", "PER", "Пётр")
    assert vault.drop_dossier("d1") == 1
    assert vault.count("d1") == 0
    assert vault.count("d2") == 1


async def test_admin_delete_requires_token(client, app, cfg) -> None:
    app.state.vault.put("dossier-a", "PER_AAAA1111", "PER", "Иван")
    r = await client.delete("/admin/dossiers/dossier-a")
    assert r.status_code in (401, 404)

    cfg.admin_token = "admin-secret"
    r = await client.delete(
        "/admin/dossiers/dossier-a", headers={"Authorization": "Bearer admin-secret"}
    )
    assert r.status_code == 200
    assert r.json()["deleted"] == 1


async def test_admin_wrong_token(client, cfg) -> None:
    cfg.admin_token = "admin-secret"
    r = await client.delete("/admin/dossiers/x", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401
