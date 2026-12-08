"""Restore original values in model output."""

from __future__ import annotations

import re

from .tokenizer import TOKEN_RE
from .vault import Vault

_SPACE_FIX = (
    (re.compile(r"[ \t]{2,}"), " "),
    (re.compile(r"\s+([,.;:!?)])"), r"\1"),
    (re.compile(r"([(])\s+"), r"\1"),
)


def _hamming(a: str, b: str) -> int:
    return sum(1 for x, y in zip(a, b, strict=False) if x != y)


class Detokenizer:
    def __init__(self, vault: Vault, fuzzy: bool = True) -> None:
        self.vault = vault
        self.fuzzy = fuzzy

    def _resolve(self, dossier: str, kind: str, suffix: str) -> str | None:
        token = f"{kind}_{suffix.upper()}"
        value = self.vault.get(dossier, token)
        if value is not None or not self.fuzzy:
            return value
        # The model occasionally drops or swaps one character inside a token.
        candidates = self.vault.tokens_like(dossier, kind)
        near = [t for t in candidates if _hamming(t.split("_", 1)[1], suffix.upper()) <= 1]
        if len(near) == 1:
            return self.vault.get(dossier, near[0])
        return None

    def restore(self, text: str, dossier: str) -> str:
        def repl(m: re.Match[str]) -> str:
            kind, suffix = m.group(1).upper(), m.group(2)
            value = self._resolve(dossier, kind, suffix)
            if value is None:
                return m.group(0)
            # Surrogates are uppercase by construction, so token case says nothing
            # about the original. Always use the stored form.
            return value

        return TOKEN_RE.sub(repl, text)

    def count_tokens(self, text: str) -> int:
        return len(TOKEN_RE.findall(text))


def tidy(text: str) -> str:
    """Remove whitespace artifacts introduced by substitution."""
    for rx, repl in _SPACE_FIX:
        text = rx.sub(repl, text)
    return text
