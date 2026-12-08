"""Request/response transformation: detect -> tokenize -> upstream -> detokenize."""

from __future__ import annotations

import copy
from collections import Counter
from typing import Any

from .detectors import Pipeline
from .tokenizer import Tokenizer

_TEXT_KEYS = ("content", "reasoning_content", "arguments", "text")


def _walk_strings(node: Any, fn) -> Any:
    """Apply fn to every string under text-bearing keys, recursively."""
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            if k in _TEXT_KEYS and isinstance(v, str):
                out[k] = fn(v)
            else:
                out[k] = _walk_strings(v, fn)
        return out
    if isinstance(node, list):
        return [_walk_strings(v, fn) for v in node]
    return node


def tokenize_payload(
    payload: dict[str, Any], dossier: str, pipeline: Pipeline, tokenizer: Tokenizer
) -> tuple[dict[str, Any], Counter[str]]:
    stats: Counter[str] = Counter()
    body = copy.deepcopy(payload)

    def transform(text: str) -> str:
        findings = pipeline.run(text)
        for f in findings:
            stats[f.kind] += 1
        return tokenizer.tokenize_text(text, dossier, findings)

    body = _walk_strings(body, transform)
    return body, stats


def detokenize_payload(payload: dict[str, Any], dossier: str, detok) -> dict[str, Any]:
    def transform(text: str) -> str:
        return detok.restore(text, dossier)

    return _walk_strings(payload, transform)


def detokenize_chunk(obj: dict[str, Any], dossier: str, detok) -> dict[str, Any]:
    return detokenize_payload(obj, dossier, detok)
