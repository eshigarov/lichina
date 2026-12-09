"""Token-to-value vault: SQLite by default, Postgres for multi-instance setups.

Both backends share one interface. Writes and reads are batched: a request with
20 entities costs one INSERT round and one SELECT round, not 40.
"""

from __future__ import annotations

import sqlite3
import threading
import time
from abc import ABC, abstractmethod
from pathlib import Path

from .crypto import Cipher

_SCHEMA_SQLITE = """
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

_SCHEMA_POSTGRES = """
CREATE TABLE IF NOT EXISTS vault (
    dossier   TEXT NOT NULL,
    token     TEXT NOT NULL,
    kind      TEXT NOT NULL,
    cipher    BYTEA NOT NULL,
    created   BIGINT NOT NULL,
    PRIMARY KEY (dossier, token)
);
CREATE INDEX IF NOT EXISTS idx_vault_created ON vault(created);
"""


class VaultBase(ABC):
    """Sync interface. Callers run it in a worker thread (see app.py)."""

    def __init__(self, cipher: Cipher, ttl_seconds: int = 0) -> None:
        self.cipher = cipher
        self.ttl = ttl_seconds

    @abstractmethod
    def put(self, dossier: str, token: str, kind: str, value: str) -> None: ...

    @abstractmethod
    def get(self, dossier: str, token: str) -> str | None: ...

    @abstractmethod
    def purge_expired(self) -> int: ...

    @abstractmethod
    def drop_dossier(self, dossier: str) -> int: ...

    @abstractmethod
    def tokens_like(self, dossier: str, kind: str) -> list[str]: ...

    @abstractmethod
    def count(self, dossier: str | None = None) -> int: ...

    @abstractmethod
    def close(self) -> None: ...

    # --- batch helpers: default to a loop, backends override -----------------
    def put_many(self, dossier: str, items: list[tuple[str, str, str]]) -> None:
        for token, kind, value in items:
            self.put(dossier, token, kind, value)

    def get_many(self, dossier: str, tokens: set[str]) -> dict[str, str]:
        out: dict[str, str] = {}
        for token in tokens:
            value = self.get(dossier, token)
            if value is not None:
                out[token] = value
        return out


class SqliteVault(VaultBase):
    def __init__(self, path: str | Path, cipher: Cipher, ttl_seconds: int = 0) -> None:
        super().__init__(cipher, ttl_seconds)
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        # The gateway calls the vault from worker threads; sqlite3 is compiled
        # serialized, but write transactions are serialized explicitly here.
        self._lock = threading.Lock()
        self._db.executescript(_SCHEMA_SQLITE)
        self._db.commit()

    def close(self) -> None:
        self._db.close()

    def put(self, dossier: str, token: str, kind: str, value: str) -> None:
        self.put_many(dossier, [(token, kind, value)])

    def put_many(self, dossier: str, items: list[tuple[str, str, str]]) -> None:
        if not items:
            return
        now = int(time.time())
        rows = [
            (dossier, token, kind, self.cipher.encrypt(value, dossier), now)
            for token, kind, value in items
        ]
        with self._lock:
            self._db.executemany(
                "INSERT OR IGNORE INTO vault(dossier, token, kind, cipher, created)"
                " VALUES (?,?,?,?,?)",
                rows,
            )
            self._db.commit()

    def get(self, dossier: str, token: str) -> str | None:
        return self.get_many(dossier, {token}).get(token)

    def get_many(self, dossier: str, tokens: set[str]) -> dict[str, str]:
        if not tokens:
            return {}
        placeholders = ",".join("?" * len(tokens))
        rows = self._db.execute(
            f"SELECT token, cipher FROM vault WHERE dossier=? AND token IN ({placeholders})",
            (dossier, *sorted(tokens)),
        ).fetchall()
        return {token: self.cipher.decrypt(blob, dossier) for token, blob in rows}

    def purge_expired(self) -> int:
        if not self.ttl:
            return 0
        cutoff = int(time.time()) - self.ttl
        with self._lock:
            cur = self._db.execute("DELETE FROM vault WHERE created < ?", (cutoff,))
            self._db.commit()
            return cur.rowcount

    def drop_dossier(self, dossier: str) -> int:
        with self._lock:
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


class PostgresVault(VaultBase):
    """Shared vault for several gateway instances.

    Requires the `postgres` extra: `pip install "lichina[postgres]"`.
    """

    def __init__(self, dsn: str, cipher: Cipher, ttl_seconds: int = 0) -> None:
        super().__init__(cipher, ttl_seconds)
        try:
            from psycopg_pool import ConnectionPool  # noqa: PLC0415
        except ImportError as exc:  # pragma: no cover - depends on extras
            raise RuntimeError(
                'Postgres backend needs extras: pip install "lichina[postgres]"'
            ) from exc
        self.dsn = dsn
        self._pool = ConnectionPool(dsn, min_size=1, max_size=8, open=True)
        with self._pool.connection() as conn:
            conn.execute(_SCHEMA_POSTGRES)

    def close(self) -> None:
        self._pool.close()

    def put(self, dossier: str, token: str, kind: str, value: str) -> None:
        self.put_many(dossier, [(token, kind, value)])

    def put_many(self, dossier: str, items: list[tuple[str, str, str]]) -> None:
        if not items:
            return
        now = int(time.time())
        rows = [
            (dossier, token, kind, self.cipher.encrypt(value, dossier), now)
            for token, kind, value in items
        ]
        with self._pool.connection() as conn:
            conn.cursor().executemany(
                "INSERT INTO vault(dossier, token, kind, cipher, created)"
                " VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                rows,
            )

    def get(self, dossier: str, token: str) -> str | None:
        return self.get_many(dossier, {token}).get(token)

    def get_many(self, dossier: str, tokens: set[str]) -> dict[str, str]:
        if not tokens:
            return {}
        with self._pool.connection() as conn:
            rows = conn.execute(
                "SELECT token, cipher FROM vault WHERE dossier=%s AND token = ANY(%s)",
                (dossier, sorted(tokens)),
            ).fetchall()
        return {token: self.cipher.decrypt(blob, dossier) for token, blob in rows}

    def purge_expired(self) -> int:
        if not self.ttl:
            return 0
        cutoff = int(time.time()) - self.ttl
        with self._pool.connection() as conn:
            cur = conn.execute("DELETE FROM vault WHERE created < %s", (cutoff,))
            return cur.rowcount or 0

    def drop_dossier(self, dossier: str) -> int:
        with self._pool.connection() as conn:
            cur = conn.execute("DELETE FROM vault WHERE dossier=%s", (dossier,))
            return cur.rowcount or 0

    def tokens_like(self, dossier: str, kind: str) -> list[str]:
        with self._pool.connection() as conn:
            rows = conn.execute(
                "SELECT token FROM vault WHERE dossier=%s AND token LIKE %s",
                (dossier, f"{kind}_%"),
            ).fetchall()
        return [r[0] for r in rows]

    def count(self, dossier: str | None = None) -> int:
        with self._pool.connection() as conn:
            if dossier is None:
                row = conn.execute("SELECT COUNT(*) FROM vault").fetchone()
            else:
                row = conn.execute(
                    "SELECT COUNT(*) FROM vault WHERE dossier=%s", (dossier,)
                ).fetchone()
        return int(row[0]) if row else 0


def open_vault(target: str | Path, cipher: Cipher, ttl_seconds: int = 0) -> VaultBase:
    """Pick a backend by target: a DSN for Postgres, a path for SQLite."""
    value = str(target)
    if value.startswith(("postgresql://", "postgres://")):
        return PostgresVault(value, cipher, ttl_seconds)
    return SqliteVault(value, cipher, ttl_seconds)


# Backwards-compatible name used across the codebase and tests.
Vault = SqliteVault
