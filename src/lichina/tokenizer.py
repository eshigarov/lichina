"""Surrogate generation.

A surrogate is deterministic per (dossier, kind, value): the same person keeps the
same token inside one dossier, and different dossiers never share tokens.
That is achieved with HMAC over the normalized value, so no plaintext lookup is
needed on the forward path.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
from collections.abc import Callable

from .crypto import derive
from .detectors.base import Finding
from .vault import VaultBase

_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
TOKEN_RE = re.compile(
    r"\b(PER|INN|SNL|OGR|KPP|CRD|PSP|TEL|EML|ADR|ACC|BIK|ZIP|ORG|SEC)_([A-Z2-7]{8})\b",
    re.IGNORECASE,
)

_PLACEHOLDER = "█"


def _b32(data: bytes) -> str:
    raw = base64.b32encode(data).decode().rstrip("=")
    return raw[:8]


def normalize(value: str) -> str:
    return " ".join(value.split()).casefold()


class Tokenizer:
    def __init__(self, master: bytes, vault: VaultBase, mode: str = "token") -> None:
        self._key = derive(master, "lichina-token-v1")
        self.vault = vault
        self.mode = mode

    def surrogate(self, dossier: str, kind: str, value: str) -> str:
        msg = f"{dossier}\x1f{kind}\x1f{normalize(value)}".encode()
        digest = hmac.new(self._key, msg, hashlib.sha256).digest()
        return f"{kind}_{_b32(digest)}"

    def tokenize_text(
        self,
        text: str,
        dossier: str,
        findings: list[Finding],
        mode_for: Callable[[str], str] | None = None,
    ) -> str:
        if not findings:
            return text
        parts: list[str] = []
        cursor = 0
        batch: list[tuple[str, str, str]] = []
        for f in findings:
            parts.append(text[cursor : f.start])
            mode = mode_for(f.kind) if mode_for is not None else self.mode
            if mode == "mask":
                parts.append(f.kind + "_" + _PLACEHOLDER * 8)
            else:
                token = self.surrogate(dossier, f.kind, f.value)
                batch.append((token, f.kind, f.value))
                parts.append(token)
            cursor = f.end
        if batch:
            self.vault.put_many(dossier, batch)
        parts.append(text[cursor:])
        return "".join(parts)
