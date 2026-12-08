from __future__ import annotations

import logging

from .helpers import inn10


async def test_no_values_in_logs(client, caplog):
    inn = inn10()
    caplog.set_level(logging.INFO, logger="lichina.audit")
    with caplog.at_level(logging.INFO, logger="lichina.audit"):
        await client.post(
            "/v1/chat/completions",
            json={"messages": [{"role": "user", "content": f"ИНН {inn}"}]},
            headers={"Authorization": "Bearer tok-a"},
        )
    joined = "\n".join(r.getMessage() for r in caplog.records)
    assert inn not in joined
    assert '"kinds"' in joined  # audit line emitted
    assert "INN" in joined
