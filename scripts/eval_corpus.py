"""Measure recall/precision of the detector pipeline on the synthetic corpus."""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from lichina.detectors import build_pipeline  # noqa: E402


def spans(text: str, value: str, kind: str) -> set[tuple[int, int, str]]:
    out = set()
    start = 0
    while True:
        i = text.find(value, start)
        if i < 0:
            break
        out.add((i, i + len(value), kind))
        start = i + 1
    return out


def main() -> int:
    corpus = Path(__file__).resolve().parent.parent / "tests" / "corpus" / "ru_pii.yaml"
    data = yaml.safe_load(corpus.read_text(encoding="utf-8"))
    pipeline = build_pipeline()

    tp: dict[str, int] = defaultdict(int)
    fn: dict[str, int] = defaultdict(int)
    fp: dict[str, int] = defaultdict(int)

    for item in data["items"]:
        text = item["text"]
        expected: set[tuple[int, int, str]] = set()
        for ent in item["entities"]:
            expected |= spans(text, ent["value"], ent["kind"])
        found = {(f.start, f.end, f.kind) for f in pipeline.run(text) if f.kind != "SEC"}
        for e in expected:
            (tp if e in found else fn)[e[2]] += 1
        for f in found - expected:
            fp[f[2]] += 1

    kinds = sorted(set(tp) | set(fn) | set(fp))
    total_tp = total_fn = total_fp = 0
    print(f"{'kind':6} {'recall':>8} {'precision':>10} {'tp':>5} {'fn':>4} {'fp':>4}")
    for k in kinds:
        r = tp[k] / (tp[k] + fn[k]) if tp[k] + fn[k] else 1.0
        p = tp[k] / (tp[k] + fp[k]) if tp[k] + fp[k] else 1.0
        total_tp += tp[k]
        total_fn += fn[k]
        total_fp += fp[k]
        print(f"{k:6} {r:8.3f} {p:10.3f} {tp[k]:5d} {fn[k]:4d} {fp[k]:4d}")

    recall = total_tp / (total_tp + total_fn) if total_tp + total_fn else 1.0
    precision = total_tp / (total_tp + total_fp) if total_tp + total_fp else 1.0
    print(
        f"\nTOTAL recall={recall:.3f} precision={precision:.3f} "
        f"tp={total_tp} fn={total_fn} fp={total_fp}"
    )

    ok = recall >= 0.95 and precision >= 0.95
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
