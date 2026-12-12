"""Copy the hand review in eval/review_contradictions.md into eval/contradiction_pairs_draft.csv.

Per pair section ("## c07 — gold label: ..."): a ticked "- [x] checked" sets verified = yes (unticked: no); a line
"Correct label: <label>" sets gold_label. Unknown labels and pair ids are reported and not applied.

Usage:  python scripts/apply_contradiction_review.py
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from investigator.contradiction.numbers import LABELS  # noqa: E402

PAIRS = ROOT / "eval" / "contradiction_pairs_draft.csv"
SHEET = ROOT / "eval" / "review_contradictions.md"
SECTION = re.compile(r"^## (c\d+) — ", re.M)
TICKED = re.compile(r"^\s*- \[x\] checked", re.I | re.M)
CORRECTION = re.compile(r"^\W*correct label\W*\s*([A-Za-z]+)", re.I | re.M)


def parse_review(text: str) -> dict[str, tuple[bool, str | None]]:
    """{pair_id: (checked, corrected label or None)} from the sheet's pair sections."""
    starts = list(SECTION.finditer(text))
    out = {}
    for m, nxt in zip(starts, starts[1:] + [None]):
        body = text[m.end():nxt.start() if nxt else len(text)]
        fix = CORRECTION.search(body)
        out[m.group(1)] = (bool(TICKED.search(body)), fix.group(1).lower() if fix else None)
    return out


def apply(rows: list[dict], review: dict[str, tuple[bool, str | None]]) -> tuple[int, int, list[str]]:
    """Update rows in place; returns (checked, labels changed, problems)."""
    by_id = {r["pair_id"]: r for r in rows}
    checked = changed = 0
    problems = []
    for pid, (tick, label) in review.items():
        r = by_id.get(pid)
        if r is None:
            problems.append(f"{pid}: not in the CSV")
            continue
        r["verified"] = "yes" if tick else "no"
        checked += tick
        if label and label not in LABELS:
            problems.append(f"{pid}: unknown label {label!r} (labels: {', '.join(LABELS)})")
        elif label and label != r["gold_label"]:
            r["gold_label"] = label
            changed += 1
    return checked, changed, problems


def main() -> None:
    with open(PAIRS, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields, rows = reader.fieldnames, list(reader)
    review = parse_review(SHEET.read_text(encoding="utf-8"))
    checked, changed, problems = apply(rows, review)
    with open(PAIRS, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(review)} pairs in the sheet: {checked} checked, {changed} labels changed")
    for p in problems:
        print("  not applied:", p)


if __name__ == "__main__":
    main()
