"""Evaluate the pipeline against an external dataset in a simple jsonl format.

Expected rows: {"text": str, "entities": [{"text": str, "type": str}, ...]}
Type names are mapped to pipeline kinds; unmapped types are ignored, and findings
of other kinds are ignored too, so the number is comparable.

Usage:
    python scripts/eval_external.py --path /tmp/ru_pii_synth.jsonl --ner
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from lichina.detectors import build_pipeline  # noqa: E402

MAP = {
    "NAME": "PER",
    "ADDRESS": "ADR",
    "GIVENNAME": "PER",
    "SURNAME": "PER",
    "CITY": "ADR",
    "STREET": "ADR",
    "BUILDINGNUM": "ADR",
    "EMAIL": "EML",
    "TELEPHONENUM": "TEL",
    "CREDITCARDNUMBER": "CRD",
    "ACCOUNTNUM": "ACC",
    "TAXNUM": "INN",
    "SOCIALNUM": "SNL",
    "IDCARDNUM": "PSP",
    "ZIPCODE": "ZIP",
}


def spans(text: str, value: str) -> list[tuple[int, int]]:
    out, start = [], 0
    while True:
        i = text.find(value, start)
        if i < 0:
            return out
        out.append((i, i + len(value)))
        start = i + 1


def _iou(a: tuple[int, int], b: tuple[int, int]) -> float:
    inter = max(0, min(a[1], b[1]) - max(a[0], b[0]))
    union = max(a[1], b[1]) - min(a[0], b[0])
    return inter / union if union else 0.0


def _match_overlap(
    expected: set[tuple[int, int, str]], found: set[tuple[int, int, str]]
) -> tuple[set, set]:
    matched_e, matched_f = set(), set()
    for e in expected:
        best, best_iou = None, 0.0
        for f in found:
            if f[2] != e[2]:
                continue
            iou = _iou((e[0], e[1]), (f[0], f[1]))
            if iou > best_iou:
                best, best_iou = f, iou
        if best is not None and best_iou >= 0.5:
            matched_e.add(e)
            matched_f.add(best)
    return matched_e, matched_f


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--path", required=True)
    ap.add_argument("--ner", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument(
        "--overlap",
        action="store_true",
        help="count a match when IoU >= 0.5 (masking reality, not span purity)",
    )
    args = ap.parse_args()

    with open(args.path, encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh if line.strip()]
    labelled = {
        MAP[e["type"]] for row in rows for e in (row.get("entities") or []) if e["type"] in MAP
    }
    if args.limit:
        rows = rows[: args.limit]

    pipeline = build_pipeline(enable_ner=args.ner)
    tp: dict[str, int] = defaultdict(int)
    fn: dict[str, int] = defaultdict(int)
    fp: dict[str, int] = defaultdict(int)
    used = 0

    if True:
        for row in rows:
            text = row["text"]
            expected: set[tuple[int, int, str]] = set()
            for ent in row.get("entities") or []:
                kind = MAP.get(ent["type"])
                if not kind:
                    continue
                for start, end in spans(text, ent["text"]):
                    expected.add((start, end, kind))
            if not expected:
                continue
            used += 1
            found = {(f.start, f.end, f.kind) for f in pipeline.run(text) if f.kind in labelled}
            if args.overlap:
                matched_expected, matched_found = _match_overlap(expected, found)
                for e in expected:
                    (tp if e in matched_expected else fn)[e[2]] += 1
                for f in found - matched_found:
                    fp[f[2]] += 1
            else:
                for e in expected:
                    (tp if e in found else fn)[e[2]] += 1
                for f in found - expected:
                    fp[f[2]] += 1

    total_tp = total_fn = total_fp = 0
    print(f"{'kind':5} {'recall':>7} {'precision':>10} {'tp':>5} {'fn':>4} {'fp':>4}")
    for kind in sorted(set(tp) | set(fn) | set(fp)):
        r = tp[kind] / (tp[kind] + fn[kind]) if tp[kind] + fn[kind] else 0.0
        p = tp[kind] / (tp[kind] + fp[kind]) if tp[kind] + fp[kind] else 0.0
        total_tp += tp[kind]
        total_fn += fn[kind]
        total_fp += fp[kind]
        print(f"{kind:5} {r:7.3f} {p:10.3f} {tp[kind]:5d} {fn[kind]:4d} {fp[kind]:4d}")

    recall = total_tp / (total_tp + total_fn) if total_tp + total_fn else 0.0
    precision = total_tp / (total_tp + total_fp) if total_tp + total_fp else 0.0
    print(
        f"\nrows={used} recall={recall:.3f} precision={precision:.3f} "
        f"tp={total_tp} fn={total_fn} fp={total_fp} (ner={args.ner})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
