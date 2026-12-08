"""Metadata-only audit log. Values must never reach this module."""

from __future__ import annotations

import json
import logging
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger("lichina.audit")


@dataclass
class Record:
    dossier: str
    direction: str
    kinds: Counter[str] = field(default_factory=Counter)
    chars: int = 0
    started: float = field(default_factory=time.perf_counter)
    extra: dict[str, Any] = field(default_factory=dict)

    def emit(self, event: str = "request") -> None:
        log.info(
            json.dumps(
                {
                    "event": event,
                    "dossier": self.dossier,
                    "direction": self.direction,
                    "kinds": dict(self.kinds),
                    "entities": sum(self.kinds.values()),
                    "chars": self.chars,
                    "ms": round((time.perf_counter() - self.started) * 1000, 2),
                    **self.extra,
                },
                ensure_ascii=False,
            )
        )
