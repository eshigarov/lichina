"""Capture mode: samples are masked, permissions are tight, review is honest."""

from __future__ import annotations

import json
import os

from lichina.capture import Capture, read_samples, review

from .helpers import inn10


def test_capture_writes_masked_only(tmp_path) -> None:
    path = tmp_path / "samples.jsonl"
    cap = Capture(path)
    cap.write("d1", "Клиент PER_AAAA1111, ИНН INN_BBBB2222", {"PER": 1, "INN": 1})

    rows = read_samples(path)
    assert len(rows) == 1
    assert rows[0]["kinds"] == {"PER": 1, "INN": 1}
    assert "PER_AAAA1111" in rows[0]["masked"]

    mode = os.stat(path).st_mode & 0o777
    assert mode == 0o600, oct(mode)


def test_review_computes_leak_rate(tmp_path) -> None:
    path = tmp_path / "samples.jsonl"
    cap = Capture(path)
    cap.write("d1", "чистый текст", {})
    cap.write("d1", "остался Иванов", {})

    answers = iter(["n", "y"])
    out: list[str] = []
    summary = review(path, ask=lambda _: next(answers), echo=out.append)

    assert summary == {"reviewed": 2, "leaked": 1, "leak_rate": 0.5}
    labels = [
        json.loads(line)
        for line in (tmp_path / "samples.jsonl.labels.jsonl").read_text().splitlines()
    ]
    assert [row["leaked"] for row in labels] == [False, True]


def test_review_quit_keeps_partial_results(tmp_path) -> None:
    path = tmp_path / "samples.jsonl"
    cap = Capture(path)
    cap.write("d1", "a", {})
    cap.write("d1", "b", {})

    answers = iter(["n", "q"])
    summary = review(path, ask=lambda _: next(answers), echo=lambda *_: None)
    assert summary["reviewed"] == 1


async def test_proxy_capture_contains_no_plaintext(cfg, upstream, tmp_path) -> None:
    import dataclasses

    import httpx

    from lichina.app import create_app

    capture_path = tmp_path / "cap.jsonl"
    app = create_app(
        dataclasses.replace(cfg, capture_path=str(capture_path)),
        transport=httpx.ASGITransport(app=upstream),
    )
    inn = inn10()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://gw"
    ) as client:
        r = await client.post(
            "/v1/chat/completions",
            json={"messages": [{"role": "user", "content": f"ИНН {inn}"}]},
            headers={"Authorization": "Bearer tok-a"},
        )
    assert r.status_code == 200

    raw = capture_path.read_text(encoding="utf-8")
    assert inn not in raw
    assert "INN_" in raw
