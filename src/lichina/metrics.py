"""Prometheus metrics without a client library.

Three series are enough to answer the operational questions: how many requests,
how slow, how much PII was seen. Labels stay bounded (endpoint, status, dossier,
kind), and no values ever reach a label.
"""

from __future__ import annotations

import threading
from collections import defaultdict
from collections.abc import Iterable


class Metrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._requests: dict[tuple[str, str, str], int] = defaultdict(int)
        self._entities: dict[str, int] = defaultdict(int)
        self._duration_sum: dict[str, float] = defaultdict(float)
        self._duration_count: dict[str, int] = defaultdict(int)
        self._blocked: dict[str, int] = defaultdict(int)

    def reset(self) -> None:
        """Test helper: drop all series."""
        with self._lock:
            self._requests.clear()
            self._entities.clear()
            self._duration_sum.clear()
            self._duration_count.clear()
            self._blocked.clear()

    def observe(
        self,
        endpoint: str,
        dossier: str,
        status: int,
        seconds: float,
        kinds: dict[str, int] | None = None,
    ) -> None:
        with self._lock:
            self._requests[(endpoint, dossier, str(status))] += 1
            self._duration_sum[endpoint] += seconds
            self._duration_count[endpoint] += 1
            for kind, count in (kinds or {}).items():
                self._entities[kind] += count

    def observe_blocked(self, endpoint: str, kinds: Iterable[str]) -> None:
        with self._lock:
            for kind in kinds:
                self._blocked[kind] += 1

    def render(self) -> str:
        with self._lock:
            lines: list[str] = [
                "# HELP lichina_requests_total Requests handled, by endpoint, dossier and status.",
                "# TYPE lichina_requests_total counter",
            ]
            for (endpoint, dossier, status), count in sorted(self._requests.items()):
                lines.append(
                    f'lichina_requests_total{{endpoint="{endpoint}",dossier="{_esc(dossier)}",'
                    f'status="{status}"}} {count}'
                )

            lines += [
                "# HELP lichina_entities_total Sensitive entities tokenized, by kind.",
                "# TYPE lichina_entities_total counter",
            ]
            for kind, count in sorted(self._entities.items()):
                lines.append(f'lichina_entities_total{{kind="{kind}"}} {count}')

            lines += [
                "# HELP lichina_blocked_total Requests rejected by policy, by kind.",
                "# TYPE lichina_blocked_total counter",
            ]
            for kind, count in sorted(self._blocked.items()):
                lines.append(f'lichina_blocked_total{{kind="{kind}"}} {count}')

            lines += [
                "# HELP lichina_request_duration_seconds_sum Total time spent handling requests.",
                "# TYPE lichina_request_duration_seconds_sum counter",
            ]
            for endpoint, total in sorted(self._duration_sum.items()):
                lines.append(
                    f'lichina_request_duration_seconds_sum{{endpoint="{endpoint}"}} {total:.6f}'
                )
            lines += [
                "# HELP lichina_request_duration_seconds_count Requests measured.",
                "# TYPE lichina_request_duration_seconds_count counter",
            ]
            for endpoint, count in sorted(self._duration_count.items()):
                lines.append(
                    f'lichina_request_duration_seconds_count{{endpoint="{endpoint}"}} {count}'
                )
            return "\n".join(lines) + "\n"


def _esc(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


METRICS = Metrics()
