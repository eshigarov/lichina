from __future__ import annotations

from lichina.detectors import build_pipeline
from lichina.proxy import tokenize_payload

from .helpers import inn10


async def test_vault_encrypted_at_rest(app, cfg):
    inn = inn10()
    tokenizer = app.state.vault  # not used; keep linters honest
    assert tokenizer is not None
    from lichina.crypto import load_master_key
    from lichina.tokenizer import Tokenizer

    vault = app.state.vault
    tok = Tokenizer(load_master_key(cfg.master_key_b64), vault)
    body, _ = tokenize_payload(
        {"messages": [{"role": "user", "content": f"ИНН {inn}"}]},
        "dossier-a",
        build_pipeline(),
        tok,
    )
    with open(cfg.db_path, "rb") as fh:
        raw = fh.read()
    assert inn.encode() not in raw
    assert b"INN_" in raw


async def test_consistency_and_isolation(app, cfg):
    from lichina.crypto import load_master_key
    from lichina.tokenizer import Tokenizer

    vault = app.state.vault
    tok = Tokenizer(load_master_key(cfg.master_key_b64), vault)
    pipe = build_pipeline()
    text = "Петров Иван Сергеевич"

    a1, _ = tokenize_payload(
        {"messages": [{"role": "user", "content": text}]}, "dossier-a", pipe, tok
    )
    a2, _ = tokenize_payload(
        {"messages": [{"role": "user", "content": text}]}, "dossier-a", pipe, tok
    )
    b1, _ = tokenize_payload(
        {"messages": [{"role": "user", "content": text}]}, "dossier-b", pipe, tok
    )

    ta = a1["messages"][0]["content"]
    assert ta == a2["messages"][0]["content"]
    assert ta != b1["messages"][0]["content"]
