"""Restore original values in model output.

Reads are batched: one SELECT for all surrogates found in the text, instead of one
query per token. The fuzzy path stays, but only for the few tokens the batch missed.
"""

from __future__ import annotations

import re

from .tokenizer import TOKEN_RE
from .vault import VaultBase

_SPACE_FIX = (
    (re.compile(r"[ \t]{2,}"), " "),
    (re.compile(r"\s+([,.;:!?)])"), r"\1"),
    (re.compile(r"([(])\s+"), r"\1"),
)


def _hamming(a: str, b: str) -> int:
    return sum(1 for x, y in zip(a, b, strict=False) if x != y)


class Detokenizer:
    def __init__(self, vault: VaultBase, fuzzy: bool = True) -> None:
        self.vault = vault
        self.fuzzy = fuzzy

    def _fuzzy_lookup(self, dossier: str, token: str, cache: dict[str, list[str]]) -> str | None:
        kind, suffix = token.split("_", 1)
        if kind not in cache:
            cache[kind] = self.vault.tokens_like(dossier, kind)
        near = [t for t in cache[kind] if _hamming(t.split("_", 1)[1], suffix) <= 1]
        if len(near) == 1:
            return self.vault.get(dossier, near[0])
        return None

    def restore(self, text: str, dossier: str) -> str:
        matches = list(TOKEN_RE.finditer(text))
        if not matches:
            return text

        keys = [f"{m.group(1).upper()}_{m.group(2).upper()}" for m in matches]
        mapping = self.vault.get_many(dossier, set(keys))

        if self.fuzzy:
            cache: dict[str, list[str]] = {}
            for token in set(keys) - mapping.keys():
                value = self._fuzzy_lookup(dossier, token, cache)
                if value is not None:
                    mapping[token] = value

        if not mapping:
            return text

        out: list[str] = []
        cursor = 0
        for match, key in zip(matches, keys, strict=True):
            value = mapping.get(key)
            if value is None:
                continue
            out.append(text[cursor : match.start()])
            out.append(value)
            cursor = match.end()
        out.append(text[cursor:])
        return "".join(out)

    def count_tokens(self, text: str) -> int:
        return len(TOKEN_RE.findall(text))


def tidy(text: str) -> str:
    """Remove whitespace artifacts introduced by substitution."""
    for rx, repl in _SPACE_FIX:
        text = rx.sub(repl, text)
    return text
