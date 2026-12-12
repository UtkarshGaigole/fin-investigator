"""Evaluate contradiction detection (layer 2, investigator/contradiction/nli.py) on eval/contradiction_pairs_draft.csv.

Three methods, each with accuracy (all pairs, real, synthetic), accuracy on the binary question "is this a genuine
conflict?" and a confusion table (rows gold, columns predicted):
  full      company/period/scope rules, rounding/recast rules on the headline amounts, then NLI (P(contradiction) >= 0.5)
  nli only  the same NLI model without any rule: shows what the rules add
  baseline  bge-small cosine similarity >= 0.9 -> conflict (genuine), else none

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
from investigator.contradiction.numbers import LABELS, RecastCheck  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402

COSINE_THRESHOLD = 0.9


def report(name: str, rows: list[dict], pred: list[str]) -> None:
    gold = [r["gold_label"] for r in rows]
    acc = lambda idx: sum(gold[i] == pred[i] for i in idx) / len(idx) if idx else float("nan")
    real = [i for i, r in enumerate(rows) if r["synthetic"] != "yes"]
    synth = [i for i, r in enumerate(rows) if r["synthetic"] == "yes"]
    binary = sum((g == "genuine") == (p == "genuine") for g, p in zip(gold, pred)) / len(rows)
    print(f"\n=== {name}: accuracy {acc(range(len(rows))):.3f} (real {acc(real):.3f}, synthetic {acc(synth):.3f}); "
          f"genuine-vs-rest accuracy {binary:.3f}")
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
    full = [classify(a, b, nli, rules=True, recast=recast) for a, b in pairs]
    alone = [classify(a, b, nli, rules=False) for a, b in pairs]

    from sentence_transformers import SentenceTransformer
    bge = SentenceTransformer(cfg["retrieval"]["dense"]["model"], device=nli.model.device)
    va = bge.encode([a.text for a, _ in pairs], normalize_embeddings=True)
    vb = bge.encode([b.text for _, b in pairs], normalize_embeddings=True)
    cos = (va * vb).sum(axis=1)
    baseline = ["genuine" if c >= COSINE_THRESHOLD else "none" for c in cos]

    report("full module (rules + NLI)", rows, [v.label for v in full])
    report("NLI alone (no rules)", rows, [v.label for v in alone])
    report(f"baseline (bge-small cosine >= {COSINE_THRESHOLD})", rows, baseline)

    print("\nErrors of the full module:")
    for r, v, va_, c in zip(rows, full, alone, cos):
        if v.label != r["gold_label"]:
            p = v.probs or va_.probs
            print(f"  {r['pair_id']} gold {r['gold_label']:<11} full {v.label:<11} P(contradiction) {p['contradiction']:.2f} "
                  f"cosine {c:.2f} | {r['text_a'][:50]!r} vs {r['text_b'][:50]!r}")
    store.close()


if __name__ == "__main__":
    main()
