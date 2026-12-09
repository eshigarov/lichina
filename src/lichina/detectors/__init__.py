"""Detector registry."""

from __future__ import annotations

from .address import AddressDetector
from .base import Detector, Finding, Pipeline, resolve
from .dictionary import DictionaryDetector
from .names import NameDetector
from .regex_ru import RegexDetector

__all__ = [
    "Detector",
    "DictionaryDetector",
    "Finding",
    "NameDetector",
    "Pipeline",
    "RegexDetector",
    "build_pipeline",
    "resolve",
]


def build_pipeline(dictionary: list[str] | None = None, enable_ner: bool = False) -> Pipeline:
    detectors: list[Detector] = [RegexDetector(), AddressDetector(), NameDetector()]
    if dictionary:
        detectors.append(DictionaryDetector(dictionary))
    if enable_ner:
        try:
            from .ner import NerDetector

            detectors.append(NerDetector())
        except Exception:  # pragma: no cover - optional dependency
            pass
    return Pipeline(detectors)
