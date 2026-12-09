"""Request/response transformation: detect -> tokenize -> upstream -> detokenize."""

from __future__ import annotations

import copy
from collections import Counter
from typing import Any

from .detectors import Pipeline
from .tokenizer import Tokenizer

_TEXT_KEYS = ("content", "reasoning_content", "arguments", "text", "delta", "output_text")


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


def _iter_texts(node: Any):
    if isinstance(node, dict):
        for key, value in node.items():
            if key in _TEXT_KEYS and isinstance(value, str):
                yield value
            else:
                yield from _iter_texts(value)
    elif isinstance(node, list):
        for item in node:
            yield from _iter_texts(item)


def check_policy(policy, pipeline: Pipeline, texts) -> None:
    """Dry-run detection so a blocked request never reaches the vault."""
    kinds: set[str] = set()
    for text in texts:
        for finding in pipeline.run(text):
            kinds.add(finding.kind)
    policy.check(sorted(kinds))


def tokenize_payload(
    payload: dict[str, Any],
    dossier: str,
    pipeline: Pipeline,
    tokenizer: Tokenizer,
    policy=None,
) -> tuple[dict[str, Any], Counter[str]]:
    stats: Counter[str] = Counter()
    body = copy.deepcopy(payload)
    # The dry run exists only to guarantee that a blocked request leaves no vault
    # entries. Without a deny list there is nothing to block, so we skip the second
    # detection pass entirely.
    if policy is not None and policy.deny:
        check_policy(policy, pipeline, list(_iter_texts(body)))
    mode_for = policy.mode_for if policy is not None else None

    def transform(text: str) -> str:
        findings = pipeline.run(text)
        for f in findings:
            stats[f.kind] += 1
        return tokenizer.tokenize_text(text, dossier, findings, mode_for)

    body = _walk_strings(body, transform)
    return body, stats


def tokenize_responses(
    payload: dict[str, Any],
    dossier: str,
    pipeline: Pipeline,
    tokenizer: Tokenizer,
    policy=None,
) -> tuple[dict[str, Any], Counter[str]]:
    """Responses API: input may be a string or a list of message items."""
    stats: Counter[str] = Counter()
    body = copy.deepcopy(payload)
    mode_for = policy.mode_for if policy is not None else None
    # The dry run exists only to guarantee that a blocked request leaves no vault
    # entries. Without a deny list there is nothing to block, so we skip the second
    # detection pass entirely.
    if policy is not None and policy.deny:
        texts = list(_iter_texts(body.get("input")))
        instructions = body.get("instructions")
        if isinstance(instructions, str):
            texts.append(instructions)
        check_policy(policy, pipeline, texts)

    def transform(text: str) -> str:
        findings = pipeline.run(text)
        for f in findings:
            stats[f.kind] += 1
        return tokenizer.tokenize_text(text, dossier, findings, mode_for)

    value = body.get("input")
    if isinstance(value, str):
        body["input"] = transform(value)
    elif isinstance(value, (list, dict)):
        body["input"] = _walk_strings(value, transform)

    instructions = body.get("instructions")
    if isinstance(instructions, str):
        body["instructions"] = transform(instructions)

    return body, stats


def tokenize_embeddings(
    payload: dict[str, Any],
    dossier: str,
    pipeline: Pipeline,
    tokenizer: Tokenizer,
    policy=None,
) -> tuple[dict[str, Any], Counter[str]]:
    """Embeddings: tokenize every input string, leave the response untouched."""
    stats: Counter[str] = Counter()
    body = copy.deepcopy(payload)
    mode_for = policy.mode_for if policy is not None else None
    # The dry run exists only to guarantee that a blocked request leaves no vault
    # entries. Without a deny list there is nothing to block, so we skip the second
    # detection pass entirely.
    if policy is not None and policy.deny:
        raw = body.get("input")
        texts = [raw] if isinstance(raw, str) else [t for t in (raw or []) if isinstance(t, str)]
        check_policy(policy, pipeline, texts)

    def transform(text: str) -> str:
        findings = pipeline.run(text)
        for f in findings:
            stats[f.kind] += 1
        return tokenizer.tokenize_text(text, dossier, findings, mode_for)

    value = body.get("input")
    if isinstance(value, str):
        body["input"] = transform(value)
    elif isinstance(value, list):
        body["input"] = [transform(v) if isinstance(v, str) else v for v in value]
    return body, stats


def detokenize_payload(payload: dict[str, Any], dossier: str, detok) -> dict[str, Any]:
    def transform(text: str) -> str:
        return detok.restore(text, dossier)

    return _walk_strings(payload, transform)


def detokenize_chunk(obj: dict[str, Any], dossier: str, detok) -> dict[str, Any]:
    return detokenize_payload(obj, dossier, detok)
