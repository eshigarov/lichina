"""Detector protocol and overlap resolution pipeline."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Finding:
    start: int
    end: int
    kind: str  # PER, INN, CRD, ...
    value: str
    priority: int = 50

    def overlaps(self, other: Finding) -> bool:
        return self.start < other.end and other.start < self.end


class Detector(Protocol):
    name: str

    def detect(self, text: str) -> Iterable[Finding]: ...


def resolve(findings: Iterable[Finding]) -> list[Finding]:
    """Keep non-overlapping findings, preferring higher priority then longer match."""
    ordered = sorted(
        findings,
        key=lambda f: (-f.priority, -(f.end - f.start), f.start),
    )
    kept: list[Finding] = []
    for f in ordered:
        if f.start >= f.end:
            continue
        if any(f.overlaps(k) for k in kept):
            continue
        kept.append(f)
    return sorted(kept, key=lambda f: f.start)


class Pipeline:
    def __init__(self, detectors: list[Detector]) -> None:
        self.detectors = detectors

    def run(self, text: str) -> list[Finding]:
        found: list[Finding] = []
        for d in self.detectors:
            found.extend(d.detect(text))
        return resolve(found)
