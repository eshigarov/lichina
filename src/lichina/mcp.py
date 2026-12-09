"""Minimal MCP server over stdio: mask / restore / inspect.

Why MCP rather than a browser extension first: an agent can call `mask` before it
pastes text into a model, and `restore` on the way back. It is a primitive, not a
guarantee — unlike the proxy, the calling agent still sees the plaintext — but it
is testable, dependency-free and works with any MCP client.

Protocol: JSON-RPC 2.0, one message per line, responses on stdout, logs on stderr.
"""

from __future__ import annotations

import json
import logging
import sys
from collections import Counter
from typing import Any, TextIO

from .config import Config
from .crypto import KeyRing, load_keys, load_master_key
from .detectors import build_pipeline
from .detokenize import Detokenizer
from .policy import PolicyResolver, PolicyViolation
from .tokenizer import Tokenizer
from .vault import open_vault

log = logging.getLogger("lichina.mcp")

PROTOCOL_VERSION = "2024-11-05"

TOOLS = [
    {
        "name": "mask",
        "description": (
            "Replace personal data with reversible surrogates. Returns the masked text "
            "and entity counts — never the values themselves."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Text to mask"},
                "dossier": {
                    "type": "string",
                    "description": "Scope for surrogate consistency (default: mcp)",
                },
            },
            "required": ["text"],
        },
    },
    {
        "name": "restore",
        "description": "Restore original values in text previously masked with the same dossier.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "dossier": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "inspect",
        "description": "List detected entity kinds and counts without changing the text.",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    },
]


class Session:
    def __init__(self, config: Config) -> None:
        vault = open_vault(
            config.db_path,
            KeyRing(load_keys(config.master_key_b64, config.old_keys_b64)),
            config.ttl_seconds,
        )
        self.vault = vault
        self.pipeline = build_pipeline(config.dictionary, config.enable_ner)
        self.tokenizer = Tokenizer(
            load_master_key(config.token_key_b64 or config.master_key_b64), vault
        )
        self.detokenizer = Detokenizer(vault)
        self.policies = (
            PolicyResolver.from_file(config.policy_path)
            if config.policy_path
            else PolicyResolver.empty()
        )

    def close(self) -> None:
        self.vault.close()

    # ---- tools -----------------------------------------------------------
    def mask(self, text: str, dossier: str = "mcp") -> dict[str, Any]:
        policy = self.policies.for_dossier(dossier)
        findings = self.pipeline.run(text)
        policy.check([f.kind for f in findings])
        masked = self.tokenizer.tokenize_text(text, dossier, findings, policy.mode_for)
        counts = Counter(f.kind for f in findings)
        return {"masked": masked, "entities": dict(counts), "dossier": dossier}

    def restore(self, text: str, dossier: str = "mcp") -> dict[str, Any]:
        return {"text": self.detokenizer.restore(text, dossier)}

    def inspect(self, text: str) -> dict[str, Any]:
        counts = Counter(f.kind for f in self.pipeline.run(text))
        return {"entities": dict(counts)}


def _result(req_id: Any, payload: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": payload}


def _error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _tool_result(payload: dict[str, Any], is_error: bool = False) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
        "isError": is_error,
    }


def handle(request: dict[str, Any], session: Session) -> dict[str, Any] | None:
    method = request.get("method")
    req_id = request.get("id")

    if method == "initialize":
        return _result(
            req_id,
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "lichina", "version": "0.1.0"},
            },
        )
    if method in {"notifications/initialized", "initialized"}:
        return None
    if method == "ping":
        return _result(req_id, {})
    if method == "tools/list":
        return _result(req_id, {"tools": TOOLS})
    if method == "tools/call":
        params = request.get("params") or {}
        name = params.get("name")
        args = params.get("arguments") or {}
        text = args.get("text", "")
        dossier = args.get("dossier", "mcp")
        try:
            if name == "mask":
                return _result(req_id, _tool_result(session.mask(text, dossier)))
            if name == "restore":
                return _result(req_id, _tool_result(session.restore(text, dossier)))
            if name == "inspect":
                return _result(req_id, _tool_result(session.inspect(text)))
        except PolicyViolation as exc:
            return _result(
                req_id,
                _tool_result({"blocked_kinds": exc.kinds}, is_error=True),
            )
        return _error(req_id, -32602, f"unknown tool: {name}")

    if req_id is None:
        return None
    return _error(req_id, -32601, f"method not found: {method}")


def serve(stdin: TextIO, stdout: TextIO, session: Session) -> None:
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            stdout.write(json.dumps(_error(None, -32700, "parse error")) + "\n")
            stdout.flush()
            continue
        response = handle(request, session)
        if response is not None:
            stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            stdout.flush()


def main() -> int:
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
    # No bearer tokens here: stdio is already a private channel to the client.
    config = Config.from_env(require_auth=False)
    session = Session(config)
    try:
        serve(sys.stdin, sys.stdout, session)
    finally:
        session.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
