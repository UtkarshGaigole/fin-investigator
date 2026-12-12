"""Evaluate contradiction detection (layer 2, investigator/contradiction/nli.py) on eval/contradiction_pairs_draft.csv.

Four methods side by side: accuracy (all pairs, real, synthetic), and precision and recall of the genuine class (a
real conflict); then a confusion table per method (rows gold, columns predicted):
  v1        company/period/scope rules, rounding/recast rules on the headline amounts, then NLI (P(contradiction) >= 0.5)
  v2        v1 plus the terminology step after scope (nli.py docstring)
  nli only  the same NLI model without any rule: shows what the rules add
  baseline  bge-small cosine similarity >= 0.9 -> conflict (genuine), else none
The official version is config contradiction.contradiction_version (marked with *).

Usage:  python scripts/eval_contradiction.py [pairs.csv] [--cpu]
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from investigator.config import load_config  # noqa: E402
from investigator.contradiction.nli import NLI, Statement, classify  # noqa: E402
from investigator.contradiction.numbers import LABELS, RecastCheck, SourceText  # noqa: E402
from investigator.retrieval.facts_lookup import alias_table  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402

COSINE_THRESHOLD = 0.9


def scores(rows: list[dict], pred: list[str]) -> list[float]:
    """[accuracy all, real, synthetic, genuine precision, genuine recall]"""
    gold = [r["gold_label"] for r in rows]
    acc = lambda idx: sum(gold[i] == pred[i] for i in idx) / len(idx) if idx else float("nan")
    real = [i for i, r in enumerate(rows) if r["synthetic"] != "yes"]
    synth = [i for i, r in enumerate(rows) if r["synthetic"] == "yes"]
    hit = sum(g == p == "genuine" for g, p in zip(gold, pred))
    said, true = pred.count("genuine"), gold.count("genuine")
    return [acc(range(len(rows))), acc(real), acc(synth), hit / said if said else float("nan"),
            hit / true if true else float("nan")]


def confusion(name: str, rows: list[dict], pred: list[str]) -> None:
    gold = [r["gold_label"] for r in rows]
    print(f"\n=== {name}")
    print("gold \\ predicted".ljust(16) + "".join(l[:8].rjust(9) for l in LABELS))
    for g in LABELS:
        n = [sum(1 for a, b in zip(gold, pred) if a == g and b == p) for p in LABELS]
        if sum(n):
            print(g.ljust(16) + "".join(str(x).rjust(9) for x in n))


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    path = Path(args[0]) if args else ROOT / "eval" / "contradiction_pairs_draft.csv"
    device = "cpu" if "--cpu" in sys.argv else None
    cfg = load_config()
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    print(f"{len(rows)} pairs ({sum(r['synthetic'] == 'yes' for r in rows)} synthetic, "
          f"{sum(r['verified'] == 'yes' for r in rows)} verified) from {path.name}")
    pairs = [(Statement(r["text_a"], r["company_a"], r["period_a"], r["source_a"], r["scope_a"]),
              Statement(r["text_b"], r["company_b"], r["period_b"], r["source_b"], r["scope_b"])) for r in rows]

    store = MetadataStore(ROOT / cfg["paths"]["database"])
    recast = RecastCheck(store.conn).later
    nli = NLI(device=device)
    v2 = dict(version="v2", aliases=alias_table(cfg["retrieval"]["facts"]["metrics"]), context=SourceText(store.conn))
    v1_out = [classify(a, b, nli, rules=True, recast=recast) for a, b in pairs]
    v2_out = [classify(a, b, nli, rules=True, recast=recast, **v2) for a, b in pairs]
    alone = [classify(a, b, nli, rules=False) for a, b in pairs]

    from sentence_transformers import SentenceTransformer
    bge = SentenceTransformer(cfg["retrieval"]["dense"]["model"], device=nli.model.device)
    va = bge.encode([a.text for a, _ in pairs], normalize_embeddings=True)
    vb = bge.encode([b.text for _, b in pairs], normalize_embeddings=True)
    cos = (va * vb).sum(axis=1)
    baseline = ["genuine" if c >= COSINE_THRESHOLD else "none" for c in cos]

    official = cfg.get("contradiction", {}).get("contradiction_version", "v1")
    methods = {"v1 (rules + NLI)": [v.label for v in v1_out], "v2 (+ terminology)": [v.label for v in v2_out],
               "NLI alone (no rules)": [v.label for v in alone],
               f"baseline (bge-small cosine >= {COSINE_THRESHOLD})": baseline}
    print(f"\n{'method':<40}{'all':>7}{'real':>7}{'synth':>7}{'gen P':>7}{'gen R':>7}   (* = official, config {official})")
    for name, pred in methods.items():
        mark = "*" if name.startswith(official + " ") else " "
        print(f"{mark}{name:<39}" + "".join(f"{x:>7.3f}" for x in scores(rows, pred)))
    for name, pred in methods.items():
        confusion(name, rows, pred)

    print("\nErrors of v1 / v2 (P(contradiction) from NLI alone):")
    for r, x, y, va_, c in zip(rows, v1_out, v2_out, alone, cos):
        if r["gold_label"] not in (x.label, y.label) or x.label != y.label:
            print(f"  {r['pair_id']} gold {r['gold_label']:<11} v1 {x.label:<11} v2 {y.label:<11} "
                  f"P(contradiction) {va_.probs['contradiction']:.2f} cosine {c:.2f} | {r['text_a'][:45]!r} vs {r['text_b'][:45]!r}")
    store.close()


if __name__ == "__main__":
    main()
