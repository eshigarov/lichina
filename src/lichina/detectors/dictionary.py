"""Custom sensitive terms (project codes, client names, ...)."""

from __future__ import annotations

import re

from .base import Finding


class DictionaryDetector:
    name = "dictionary"

    def __init__(self, terms: list[str], kind: str = "SEC", priority: int = 68) -> None:
        cleaned = sorted({t.strip() for t in terms if t.strip()}, key=len, reverse=True)
        self.kind = kind
        self.priority = priority
        self._terms = cleaned
        self._rx = (
            re.compile(
                "|".join(rf"(?<![\w-]){re.escape(t)}(?![\w-])" for t in cleaned),
                re.IGNORECASE,
            )
            if cleaned
            else None
        )

    def detect(self, text: str) -> list[Finding]:
        if self._rx is None:
            return []
        return [
            Finding(m.start(), m.end(), self.kind, m.group(0), self.priority)
            for m in self._rx.finditer(text)
        ]
