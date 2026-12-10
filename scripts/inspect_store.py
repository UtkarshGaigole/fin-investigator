"""Quick sanity check of the database after ingestion. Paste its output back to your mentor.

Usage:  python scripts/inspect_store.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from investigator.config import load_config  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402


def main() -> None:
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
    rows = c.execute("""
        SELECT entity_name, concept, period_start, period_end, COUNT(DISTINCT value) nvals,
               GROUP_CONCAT(DISTINCT value) vals
        FROM facts WHERE unit='USD' AND taxonomy='us-gaap'
        GROUP BY cik, concept, period_start, period_end HAVING nvals > 1
        ORDER BY entity_name LIMIT 15""").fetchall()
    for r in rows:
        print(f"  {r['entity_name'][:20]:20} {r['concept'][:45]:45} {r['period_start']}..{r['period_end']}: {r['vals']}")
    total = c.execute("""SELECT COUNT(*) FROM (SELECT 1 FROM facts WHERE unit='USD' AND taxonomy='us-gaap'
        GROUP BY cik, concept, period_start, period_end HAVING COUNT(DISTINCT value) > 1)""").fetchone()[0]
    print(f"  total candidate groups: {total}")
    store.close()


if __name__ == "__main__":
    main()
