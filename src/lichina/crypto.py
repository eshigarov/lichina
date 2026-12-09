"""AES-256-GCM helpers and key derivation."""

from __future__ import annotations

import base64
import os
import secrets
from typing import Protocol

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


def generate_key() -> str:
    """Return a fresh base64-encoded 32-byte master key."""
    return base64.b64encode(secrets.token_bytes(32)).decode()


def load_master_key(raw_b64: str | None) -> bytes:
    if not raw_b64:
        raise RuntimeError("LICHINA_KEY is not set. Generate one with: python -m lichina keygen")
    key = base64.b64decode(raw_b64)
    if len(key) != 32:
        raise RuntimeError("LICHINA_KEY must be base64 of exactly 32 bytes")
    return key


def load_keys(raw_current: str | None, raw_old: str | None = None) -> list[bytes]:
    keys = [load_master_key(raw_current)]
    for part in (raw_old or "").split(","):
        part = part.strip()
        if part:
            keys.append(load_master_key(part))
    return keys


def derive(master: bytes, info: str) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=info.encode()).derive(master)


class Cipher(Protocol):
    def encrypt(self, value: str, dossier: str) -> bytes: ...
    def decrypt(self, blob: bytes, dossier: str) -> str: ...


class KeyRing:
    """Current key for encryption, older keys still accepted for decryption.

    Rotation happens by moving the old key into LICHINA_OLD_KEYS: existing records
    keep decrypting, new ones are written with the new key, and the old key can be
    dropped once the TTL has passed.
    """

    def __init__(self, keys: list[bytes]) -> None:
        if not keys:
            raise RuntimeError("at least one key is required")
        self._ciphers = [AESGCM(derive(k, "lichina-vault-v1")) for k in keys]

    def encrypt(self, value: str, dossier: str) -> bytes:
        nonce = os.urandom(12)
        return nonce + self._ciphers[0].encrypt(nonce, value.encode(), VaultCipher._aad(dossier))

    def decrypt(self, blob: bytes, dossier: str) -> str:
        nonce, ct = blob[:12], blob[12:]
        for cipher in self._ciphers:
            try:
                return cipher.decrypt(nonce, ct, VaultCipher._aad(dossier)).decode()
            except Exception:  # noqa: BLE001 - InvalidTag means "try the next key"
                continue
        raise ValueError("cannot decrypt: no matching key")


class VaultCipher:
    """Encrypts values; AAD binds ciphertext to a dossier."""

    def __init__(self, master: bytes) -> None:
        self._aes = AESGCM(derive(master, "lichina-vault-v1"))

    @staticmethod
    def _aad(dossier: str) -> bytes:
        return f"dossier:{dossier}".encode()

    def encrypt(self, value: str, dossier: str) -> bytes:
        nonce = os.urandom(12)
        ct = self._aes.encrypt(nonce, value.encode(), self._aad(dossier))
        return nonce + ct

    def decrypt(self, blob: bytes, dossier: str) -> str:
        nonce, ct = blob[:12], blob[12:]
        return self._aes.decrypt(nonce, ct, self._aad(dossier)).decode()
