"""Incremental detokenization for SSE streams.

Strategy: hold back the tail of the buffer, then emit only up to the last
non-word boundary. Surrogates are whole words, so cutting at a boundary can
never hand a half-written token to the client.
"""

from __future__ import annotations

import re

from .detokenize import Detokenizer

_BOUNDARY = re.compile(r"[^0-9A-Za-z_\u0400-\u04FF]")


class StreamRestorer:
    def __init__(self, detok: Detokenizer, dossier: str, max_hold: int = 24) -> None:
        self._detok = detok
        self._dossier = dossier
        self._max_hold = max_hold
        self._buf = ""
        self._pending: str = ""

    def _safe_cut(self, buf: str) -> int:
        cut = len(buf) - self._max_hold
        if cut <= 0:
            return 0
        # never cut inside a word (tokens are words)
        while cut > 0 and not _BOUNDARY.match(buf[cut - 1]):
            cut -= 1
        return cut

    def feed(self, chunk: str) -> str:
        self._buf += chunk
        cut = self._safe_cut(self._buf)
        if cut <= 0:
            return ""
        head, self._buf = self._buf[:cut], self._buf[cut:]
        return self._detok.restore(head, self._dossier)

    def flush(self) -> str:
        tail, self._buf = self._buf, ""
        return self._detok.restore(tail, self._dossier)
