"""Quick sanity check of the database after ingestion. Paste its output back to your mentor.

Usage:  python scripts/inspect_store.py
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from investigator.config import load_config  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # Windows pipes default to cp1252, which has no "▪"
    store = MetadataStore(load_config()["paths"]["database"])
    c = store.conn
    print("STATS:", store.stats())

    print("\nDOCUMENTS PER COMPANY AND TYPE")
    for r in c.execute("SELECT ticker, COALESCE(doc_type, form_type, file_format) t, COUNT(*) n, "
                       "SUM(n_chars) chars FROM documents GROUP BY ticker, t ORDER BY ticker, t"):
        print(f"  {r['ticker'] or '?':5} {r['t']:28} docs={r['n']:2}  chars={r['chars']:,}")

    print("\nONE SAMPLE CHUNK PER FORMAT (first 300 chars)")
    for fmt in ("html", "pdf", "txt"):
        r = c.execute("SELECT d.ticker, d.form_type, ch.section, ch.page, ch.text FROM chunks ch "
                      "JOIN documents d USING(doc_id) WHERE d.file_format=? "
                      "ORDER BY ch.chunk_id LIMIT 1 OFFSET (SELECT COUNT(*)/2 FROM chunks c2 "
                      "JOIN documents d2 USING(doc_id) WHERE d2.file_format=?)", (fmt, fmt)).fetchone()
        if r:
            print(f"--- {fmt} | {r['ticker']} {r['form_type']} | section={r['section']} | page={r['page']}")
            print(r["text"][:300].replace("\n", " / "))

    print("\nCHUNKS WITHOUT A SECTION HEADING (share per document type)")
    for r in c.execute("SELECT COALESCE(d.doc_type, d.form_type) t, "
                       "ROUND(AVG(ch.section IS NULL)*100,1) pct FROM chunks ch JOIN documents d USING(doc_id) "
                       "GROUP BY t"):
        print(f"  {r['t']}: {r['pct']}% without section")

    print("\nPOSSIBLE RESTATEMENTS: same company, concept and period reported with different values")
    print("  (only facts from the 10-K/10-Q filings in our corpus, amendments included)")
    groups = store.restatement_candidates()
    print(f"  total groups: {len(groups)}  by label: {dict(Counter(g['label'] for g in groups).most_common())}")
    per_co = Counter((g["entity_name"], g["label"]) for g in groups)
    for name in sorted({g["entity_name"] for g in groups}):
        print(f"  {name[:30]:30} " + "  ".join(f"{lab}={per_co[(name, lab)]}"
                                               for lab in ("material", "rounding", "sign_flip")))
    print("  10 material groups with the largest relative difference:")
    for g in sorted((g for g in groups if g["label"] == "material"), key=lambda g: -g["rel_diff"])[:10]:
        vals = ", ".join(f"{v:,.0f}" for v in g["values"])
        print(f"    {g['rel_diff']:6.1%}  {g['entity_name'][:20]:20} {g['concept'][:45]:45} "
              f"{g['period_start']}..{g['period_end']}: {vals}")
    print("  Note: only us-gaap concepts are checked; company-specific concepts "
          "(e.g. Microsoft's own cash-flow lines) are missed.")
    store.close()


if __name__ == "__main__":
    main()
