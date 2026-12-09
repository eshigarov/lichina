"""Fail-closed: the proxy only forwards endpoints it can sanitize.

Anything else must 404. A transparent catch-all proxy would look convenient and
would quietly forward un-tokenized payloads - the worst possible default.
"""

from __future__ import annotations

import pytest

UNSUPPORTED = [
    ("/v1/audio/transcriptions", {"file": "x"}),
    ("/v1/images/generations", {"prompt": "x"}),
    ("/v1/fine_tuning/jobs", {"model": "m"}),
    ("/v1/files", {"purpose": "fine-tune"}),
]


@pytest.mark.parametrize(("path", "body"), UNSUPPORTED)
async def test_unsupported_paths_are_not_proxied(client, captured, path, body) -> None:
    r = await client.post(path, json=body, headers={"Authorization": "Bearer tok-a"})
    assert r.status_code == 404
    assert captured == []


async def test_unknown_path_with_valid_token_still_404(client, captured) -> None:
    r = await client.post("/v1/anything", json={"x": 1}, headers={"Authorization": "Bearer tok-a"})
    assert r.status_code == 404
    assert captured == []
