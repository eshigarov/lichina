"""MCP server: protocol basics and mask/restore round trip."""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from lichina.config import Config
from lichina.crypto import generate_key
from lichina.mcp import PROTOCOL_VERSION, Session, handle

from .helpers import inn10


@pytest.fixture
def session(tmp_path, cfg):
    s = Session(
        Config(
            master_key_b64=cfg.master_key_b64,
            db_path=str(tmp_path / "mcp.db"),
            auth={"t": "d"},
        )
    )
    yield s
    s.close()


def call(session, name: str, **arguments):
    return handle(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        },
        session,
    )


def payload(response) -> dict:
    return json.loads(response["result"]["content"][0]["text"])


def test_initialize(session) -> None:
    r = handle({"jsonrpc": "2.0", "id": 1, "method": "initialize"}, session)
    assert r["result"]["protocolVersion"] == PROTOCOL_VERSION
    assert "tools" in r["result"]["capabilities"]


def test_tools_list(session) -> None:
    r = handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, session)
    names = {t["name"] for t in r["result"]["tools"]}
    assert names == {"mask", "restore", "inspect"}


def test_mask_and_restore_roundtrip(session) -> None:
    text = f"Клиент Петров Иван Сергеевич, ИНН {inn10()}"
    masked = payload(call(session, "mask", text=text, dossier="d1"))
    assert "Петров" not in masked["masked"]
    assert masked["entities"]["PER"] == 1
    assert "INN" in masked["entities"]

    restored = payload(call(session, "restore", text=masked["masked"], dossier="d1"))
    assert restored["text"] == text


def test_inspect_returns_counts_only(session) -> None:
    text = f"ИНН {inn10()}"
    body = payload(call(session, "inspect", text=text))
    assert body["entities"] == {"INN": 1}
    assert inn10() not in json.dumps(body)


def test_policy_block_returns_error(session) -> None:
    session.policies = type(session.policies)(
        default=__import__("lichina.policy", fromlist=["Policy"]).Policy(deny=frozenset({"PSP"}))
    )
    r = call(session, "mask", text="Паспорт 45 10 № 123456")
    assert r["result"]["isError"] is True
    assert payload(r)["blocked_kinds"] == ["PSP"]


def test_unknown_method(session) -> None:
    r = handle({"jsonrpc": "2.0", "id": 7, "method": "nope"}, session)
    assert r["error"]["code"] == -32601


def test_stdio_smoke(tmp_path) -> None:
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "mask", "arguments": {"text": f"ИНН {inn10()}"}},
    }
    env = {
        **os.environ,
        "LICHINA_KEY": generate_key(),
        "LICHINA_DB": str(tmp_path / "stdio.db"),
    }
    script = "from lichina.mcp import main; raise SystemExit(main())"
    proc = subprocess.run(
        [sys.executable, "-c", script],
        input=json.dumps(request) + "\n",
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    line = proc.stdout.strip().splitlines()[-1]
    response = json.loads(line)
    body = json.loads(response["result"]["content"][0]["text"])
    assert body["entities"] == {"INN": 1}
