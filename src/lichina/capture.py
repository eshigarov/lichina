"""Sample capture for evaluating detectors on real traffic.

The file contains the *masked* text - the same thing that was sent to the provider.
It is still sensitive: a reviewer reads it to spot what the detectors missed, which
means the file inherits the classification of the traffic. Hence 0600, local only,
and off by default.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path


class Capture:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        # Create with restrictive permissions before anything is written.
        fd = os.open(self.path, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
        os.close(fd)

    def write(self, dossier: str, masked: str, kinds: dict[str, int]) -> None:
        record = {
            "ts": int(time.time()),
            "dossier": dossier,
            "chars": len(masked),
            "kinds": kinds,
            "masked": masked,
        }
        line = json.dumps(record, ensure_ascii=False)
        with self._lock, open(self.path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")


def read_samples(path: str | Path) -> list[dict]:
    rows: list[dict] = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def review(path: str | Path, ask=input, echo=print) -> dict[str, float | int]:
    """Interactive labelling: did anything identifiable survive masking?

    Returns a summary. Labels are appended next to the samples, one per line, so a
    second reviewer can audit the first.
    """
    rows = read_samples(path)
    labels_path = Path(str(path) + ".labels.jsonl")
    leaked = 0
    usable = 0

    for index, row in enumerate(rows, start=1):
        echo(f"--- [{index}/{len(rows)}] dossier={row.get('dossier')} kinds={row.get('kinds')}")
        echo(row.get("masked", ""))
        answer = str(ask("Остались узнаваемые данные? [y/N/q] ")).strip().lower()
        if answer in {"q", "quit", "exit"}:
            break
        usable += 1
        leaked += 1 if answer in {"y", "yes", "д", "да"} else 0
        with open(labels_path, "a", encoding="utf-8") as fh:
            fh.write(
                json.dumps(
                    {
                        "ts": row.get("ts"),
                        "dossier": row.get("dossier"),
                        "leaked": answer in {"y", "yes", "д", "да"},
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )

    rate = leaked / usable if usable else 0.0
    echo(f"reviewed={usable} leaked={leaked} leak_rate={rate:.3f}")
    return {"reviewed": usable, "leaked": leaked, "leak_rate": rate}
