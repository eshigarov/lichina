"""Per-dossier policy: irreversible masking, hard blocks, kind filtering.

Deliberately small and file-based: a policy that cannot be read and diffed in a
pull request is not a policy a security team will trust.

    default:
      mode: token          # token | mask
      deny: [PSP]          # request is rejected, nothing is sent upstream
      only: []             # if non-empty, only these kinds are processed
    dossiers:
      analytics:
        mode: mask
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

log = logging.getLogger("lichina.policy")

MODES = {"token", "mask"}


class PolicyViolation(Exception):
    """Raised when a request carries kinds the policy forbids."""

    def __init__(self, kinds: list[str]) -> None:
        self.kinds = kinds
        super().__init__(f"policy forbids: {', '.join(kinds)}")


@dataclass(frozen=True)
class Policy:
    mode: str = "token"
    deny: frozenset[str] = field(default_factory=frozenset)
    only: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValueError(f"unknown mode {self.mode!r}; expected one of {sorted(MODES)}")

    def applies_to(self, kind: str) -> bool:
        return not self.only or kind in self.only

    def check(self, kinds: list[str]) -> None:
        blocked = sorted({k for k in kinds if k in self.deny})
        if blocked:
            raise PolicyViolation(blocked)

    def mode_for(self, kind: str) -> str:
        """Kinds outside `only` stay tokenized: irreversible masking is opt-in."""
        return self.mode if self.applies_to(kind) else "token"


class PolicyResolver:
    """Policy snapshot with optional hot reload from a YAML file.

    The file stays the source of truth: it is reviewed in a pull request and diffed
    like code. Reload swaps an immutable snapshot, so in-flight requests keep the
    policy they started with.
    """

    def __init__(
        self,
        default: Policy,
        dossiers: dict[str, Policy] | None = None,
        source_path: str | None = None,
    ) -> None:
        self._default = default
        self._dossiers = dict(dossiers or {})
        self.source_path = source_path
        self._lock = threading.Lock()
        self._mtime: float | None = self._stat() if source_path else None

    @property
    def default(self) -> Policy:
        return self._default

    @property
    def dossiers(self) -> dict[str, Policy]:
        return dict(self._dossiers)

    def for_dossier(self, dossier: str) -> Policy:
        return self._dossiers.get(dossier, self._default)

    def _stat(self) -> float | None:
        if not self.source_path:
            return None
        try:
            return Path(self.source_path).stat().st_mtime
        except OSError:
            return None

    def reload_if_changed(self) -> bool:
        """Rebuild from disk when the file changed. Returns True if reloaded."""
        if not self.source_path:
            return False
        mtime = self._stat()
        if mtime is None or mtime == self._mtime:
            return False
        with self._lock:
            if mtime == self._mtime:
                return False
            fresh = type(self).from_file(self.source_path)
            self._default = fresh._default
            self._dossiers = fresh._dossiers
            self._mtime = mtime
            log.info("policy reloaded from %s", self.source_path)
            return True

    def describe(self) -> dict[str, Any]:
        def dump(p: Policy) -> dict[str, Any]:
            return {
                "mode": p.mode,
                "deny": sorted(p.deny),
                "only": sorted(p.only),
            }

        return {
            "source": self.source_path,
            "default": dump(self._default),
            "dossiers": {name: dump(p) for name, p in sorted(self._dossiers.items())},
        }

    @classmethod
    def from_file(cls, path: str | Path) -> PolicyResolver:
        raw: dict[str, Any] = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        return cls(
            default=_policy(raw.get("default") or {}),
            dossiers={
                name: _policy(body or {}) for name, body in (raw.get("dossiers") or {}).items()
            },
            source_path=str(path),
        )

    @classmethod
    def empty(cls) -> PolicyResolver:
        return cls(Policy())


def _policy(body: dict[str, Any]) -> Policy:
    return Policy(
        mode=str(body.get("mode", "token")),
        deny=frozenset(body.get("deny") or []),
        only=frozenset(body.get("only") or []),
    )
