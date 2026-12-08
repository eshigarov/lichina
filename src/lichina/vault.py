"""Token-to-value vault backed by SQLite, encrypted at rest."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from .crypto import VaultCipher

_SCHEMA = """
CREATE TABLE IF NOT EXISTS vault (
    dossier   TEXT NOT NULL,
    token     TEXT NOT NULL,
    kind      TEXT NOT NULL,
    cipher    BLOB NOT NULL,
    created   INTEGER NOT NULL,
    PRIMARY KEY (dossier, token)
);
CREATE INDEX IF NOT EXISTS idx_vault_created ON vault(created);
"""


class Vault:
    def __init__(self, path: str | Path, cipher: VaultCipher, ttl_seconds: int = 0) -> None:
        self.path = str(path)
        self.cipher = cipher
        self.ttl = ttl_seconds
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        self._db.executescript(_SCHEMA)
        self._db.commit()

    def close(self) -> None:
        self._db.close()

    def put(self, dossier: str, token: str, kind: str, value: str) -> None:
        blob = self.cipher.encrypt(value, dossier)
        self._db.execute(
            "INSERT OR IGNORE INTO vault(dossier, token, kind, cipher, created) VALUES (?,?,?,?,?)",
            (dossier, token, kind, blob, int(time.time())),
        )
        self._db.commit()

    def get(self, dossier: str, token: str) -> str | None:
        row = self._db.execute(
            "SELECT cipher FROM vault WHERE dossier=? AND token=?", (dossier, token)
        ).fetchone()
        if row is None:
            return None
        return self.cipher.decrypt(row[0], dossier)

    def purge_expired(self) -> int:
        if not self.ttl:
            return 0
        cutoff = int(time.time()) - self.ttl
        cur = self._db.execute("DELETE FROM vault WHERE created < ?", (cutoff,))
        self._db.commit()
        return cur.rowcount

    def drop_dossier(self, dossier: str) -> int:
        cur = self._db.execute("DELETE FROM vault WHERE dossier=?", (dossier,))
        self._db.commit()
        return cur.rowcount

    def tokens_like(self, dossier: str, kind: str) -> list[str]:
        rows = self._db.execute(
            "SELECT token FROM vault WHERE dossier=? AND token LIKE ?",
            (dossier, f"{kind}_%"),
        ).fetchall()
        return [r[0] for r in rows]

    def count(self, dossier: str | None = None) -> int:
        if dossier is None:
            row = self._db.execute("SELECT COUNT(*) FROM vault").fetchone()
        else:
            row = self._db.execute(
                "SELECT COUNT(*) FROM vault WHERE dossier=?", (dossier,)
            ).fetchone()
        return int(row[0])
