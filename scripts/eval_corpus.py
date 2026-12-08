"""Measure recall/precision of the detector pipeline on the synthetic corpus.

Two blocks: "base" (fixed-shape identifiers) and "hard" (names/orgs without a
shape, plus negative controls). The gate applies to base always; hard is gated
only with --ner, because rules alone cannot see those entities.
"""

from __future__ import annotations

import argparse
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


def score(items: list[dict], pipeline) -> tuple[int, int, int, dict, dict, dict]:
    tp: dict[str, int] = defaultdict(int)
    fn: dict[str, int] = defaultdict(int)
    fp: dict[str, int] = defaultdict(int)

    for item in items:
        text = item["text"]
        expected: set[tuple[int, int, str]] = set()
        for ent in item["entities"]:
            expected |= spans(text, ent["value"], ent["kind"])
        found = {(f.start, f.end, f.kind) for f in pipeline.run(text) if f.kind != "SEC"}
        for e in expected:
            (tp if e in found else fn)[e[2]] += 1
        for f in found - expected:
            fp[f[2]] += 1

    return sum(tp.values()), sum(fn.values()), sum(fp.values()), tp, fn, fp


def report(name: str, tp, fn, fp) -> tuple[float, float]:
    recall = tp / (tp + fn) if tp + fn else 1.0
    precision = tp / (tp + fp) if tp + fp else 1.0
    print(f"{name:6} recall={recall:.3f} precision={precision:.3f} tp={tp} fn={fn} fp={fp}")
    return recall, precision


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ner", action="store_true", help="enable the optional Natasha adapter")
    args = parser.parse_args()

    corpus = Path(__file__).resolve().parent.parent / "tests" / "corpus" / "ru_pii.yaml"
    data = yaml.safe_load(corpus.read_text(encoding="utf-8"))
    pipeline = build_pipeline(enable_ner=args.ner)

    base = [i for i in data["items"] if not i.get("hard")]
    hard = [i for i in data["items"] if i.get("hard")]

    b_tp, b_fn, b_fp, *_ = score(base, pipeline)
    h_tp, h_fn, h_fp, h_k_tp, h_k_fn, h_k_fp = score(hard, pipeline)

    b_recall, b_precision = report("base", b_tp, b_fn, b_fp)
    h_recall, h_precision = report("hard", h_tp, h_fn, h_fp)

    for kind in sorted(set(h_k_tp) | set(h_k_fn) | set(h_k_fp)):
        r = h_k_tp[kind] / (h_k_tp[kind] + h_k_fn[kind]) if h_k_tp[kind] + h_k_fn[kind] else 1.0
        p = h_k_tp[kind] / (h_k_tp[kind] + h_k_fp[kind]) if h_k_tp[kind] + h_k_fp[kind] else 1.0
        print(
            f"  {kind:4} recall={r:.3f} precision={p:.3f} tp={h_k_tp[kind]} "
            f"fn={h_k_fn[kind]} fp={h_k_fp[kind]}"
        )

    ok = b_recall >= 0.95 and b_precision >= 0.95
    if args.ner:
        ok = ok and h_recall >= 0.80
    print("RESULT:", "PASS" if ok else "FAIL", f"(ner={args.ner})")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
