"""Checks for the draft evaluation questions, set 2 (eval/queries_set2_draft.csv, eval/judgments_set2_draft.csv).

1. Evidence: every gold_evidence quote is found in at least one stored chunk of the document it names
   (accession, or file name for PDFs without one). Case, whitespace and table pipes are ignored. Plain text
   comparison only: none of the project's retrieval code is used.
2. Separation from training: no evidence chunk, and no chunk in the judgments draft, is a source_chunk_id of
   train/query_types.csv (only that column is used).
3. Judgments draft: every chunk exists, contains its quote, belongs to the question's companies, and its
   'piece' number points to an existing evidence piece.
4. XBRL: every "us-gaap:Concept start..end = value" entry in xbrl_check matches the facts table.
5. Leak check: no new question has cosine similarity > 0.85 (bge-small, no prefix) with, or shares 5 or more
   consecutive words with, any question in eval/queries.csv (q01-q25) or train/query_types.csv.
   Prints the highest remaining similarity for both comparisons.
6. Counts per type and per company.
With --review, also writes eval/review_set2.md: per question the answer, each evidence quote with the SEC link
of its filing (documents.source_url), and the alternatives from the judgments draft, for checking by hand.

Usage:  python eval/check_set2.py [--cpu] [--no-leak] [--review [--force]]
--review never overwrites a sheet with ticked boxes; --force does.
"""
from __future__ import annotations

import csv
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "train"))

DRAFT = ROOT / "eval" / "queries_set2_draft.csv"
JUDGMENTS = ROOT / "eval" / "judgments_set2_draft.csv"
TYPES = ["exact", "semantic", "temporal", "relational", "multi_hop", "contradiction", "unanswerable"]
TICKERS = ["AAPL", "AMD", "INTC", "MSFT", "NVDA"]
PIECE_SPLIT = re.compile(r";\s*(?=[^|;]+\|[^|]*\|)")  # pieces are ';'-separated; split only before 'source|section|'
XBRL = re.compile(r"(us-gaap:\w+)\s+(\d{4}-\d{2}-\d{2})?\.\.(\d{4}-\d{2}-\d{2})\s*=\s*(-?\d+)")


def norm(text: str) -> str:
    text = " ".join(text.lower().replace("|", " ").split())
    return text.replace("$ ", "$").replace(" %", "%")


def pieces(evidence: str) -> list[tuple[str, str, str]]:
    """(source, section, quote) per evidence piece."""
    out = []
    for p in PIECE_SPLIT.split(evidence.strip()) if evidence.strip() else []:
        source, section, quote = p.split("|", 2)
        out.append((source.strip(), section.strip(), quote.strip()))
    return out


def chunks_of(conn: sqlite3.Connection, source: str) -> list[tuple[int, str, str]]:
    """(chunk_id, text, ticker) of the document(s) with this accession or file name."""
    return [(cid, text, tk) for cid, text, tk, acc, path in conn.execute(
        "SELECT c.chunk_id, c.text, d.ticker, d.accession, d.source_path FROM chunks c JOIN documents d USING (doc_id)")
        if source in (acc, re.split(r"[\\/]", path)[-1])]


def write_review(conn: sqlite3.Connection, rows: list[dict], set_no: int = 2, judgments: Path = JUDGMENTS,
                 force: bool = False) -> Path:
    """Review sheet eval/review_set<set_no>.md. Set 1: write_review(conn, set-1 rows of queries.csv, 1, pooled_judgments.csv).
    Refuses to overwrite a sheet with ticked boxes ([x]) unless force: the ticks are the record of the hand check."""
    path = ROOT / "eval" / f"review_set{set_no}.md"
    if not force and path.exists() and "[x]" in path.read_text(encoding="utf-8"):
        raise FileExistsError(f"{path.name} has ticked boxes; it was not overwritten (use --force to overwrite)")
    urls = {}
    for acc, path, url in conn.execute("SELECT accession, source_path, source_url FROM documents"):
        urls[acc or ""] = urls.get(acc or "") or url
        urls[re.split(r"[\\/]", path)[-1]] = url
    alts: dict[str, list[dict]] = {}
    if judgments.exists():
        with open(judgments, encoding="utf-8", newline="") as fh:
            for j in csv.DictReader(fh):
                if j["relevant"].strip().lower() == "yes":  # a chunk judged "no" is not an alternative
                    alts.setdefault(j["query_id"], []).append(j)
    out = [f"# Evaluation questions, set {set_no}" + (" (draft)" if set_no == 2 else "") + ": review sheet", "",
           "AI-drafted. For each question: open the link, find the quote (Ctrl+F a few words), check the answer.", ""]
    for r in rows:
        out += [f"## {r['id']} ({r['query_type']}, {r['companies']})", "", f"**Question:** {r['query']}", "",
                f"**Answer:** {r['gold_answer']}", ""]
        if r.get("confound_label"):
            out.append(f"**Confound:** {r['confound_label']}  ")
        if r.get("xbrl_check"):
            out.append(f"**XBRL:** {r['xbrl_check']}  ")
        for i, (source, section, quote) in enumerate(pieces(r["gold_evidence"]), 1):
            out.append(f"{i}. [{source}]({urls.get(source, '')}), {section}: \"{quote}\"")
        if not pieces(r["gold_evidence"]):
            out.append("_No evidence (unanswerable)._")
        a = alts.get(r["id"], [])
        if a:
            out.append(f"\nAlternatives in {'the judgments draft' if set_no == 2 else judgments.name}: {len(a)} chunks "
                       f"({', '.join(sorted({j['accession_or_file'] for j in a}))})")
        out += ["", "- [ ] checked", ""]
    path.write_text("\n".join(out), encoding="utf-8")
    return path


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    conn = sqlite3.connect(f"file:{ROOT / 'data' / 'processed' / 'investigator.db'}?mode=ro", uri=True)
    with open(DRAFT, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    with open(ROOT / "train" / "query_types.csv", encoding="utf-8", newline="") as fh:
        train_rows = list(csv.DictReader(fh))
    train_chunks = {int(r["source_chunk_id"]) for r in train_rows if r["source_chunk_id"]}
    problems: list[str] = []
    doc_cache: dict[str, list] = {}

    # 1-2. evidence quotes
    for r in rows:
        for i, (source, _, quote) in enumerate(pieces(r["gold_evidence"]), 1):
            docs = doc_cache.setdefault(source, chunks_of(conn, source))
            hits = [cid for cid, text, _ in docs if norm(quote) in norm(text)]
            if not docs:
                problems.append(f"{r['id']} piece {i}: no stored document '{source}'")
            elif not hits:
                problems.append(f"{r['id']} piece {i}: quote not found in {source}: {quote}")
            if set(hits) & train_chunks:
                problems.append(f"{r['id']} piece {i}: quote matches training source chunk(s) {sorted(set(hits) & train_chunks)}")

    # 3. judgments draft
    n_judged = 0
    if JUDGMENTS.exists():
        evidence = {r["id"]: pieces(r["gold_evidence"]) for r in rows}
        companies = {r["id"]: set(r["companies"].split(";")) for r in rows}
        with open(JUDGMENTS, encoding="utf-8", newline="") as fh:
            for j in csv.DictReader(fh):
                n_judged += 1
                cid = int(j["chunk_id"])
                row = conn.execute("SELECT c.text, d.ticker FROM chunks c JOIN documents d USING (doc_id) "
                                   "WHERE c.chunk_id = ?", (cid,)).fetchone()
                tag = f"judgment {j['query_id']} chunk {cid}"
                if not row:
                    problems.append(f"{tag}: chunk not in the store")
                    continue
                if cid in train_chunks:
                    problems.append(f"{tag}: is a training source chunk")
                if j["quote"] and norm(j["quote"]) not in norm(row[0]):
                    problems.append(f"{tag}: quote not in the chunk")
                if row[1] not in companies.get(j["query_id"], set()):
                    problems.append(f"{tag}: company {row[1]} not among the question's companies")
                piece = int(j["piece"]) if (j.get("piece") or "").strip() else None
                if piece is not None and not 1 <= piece <= len(evidence.get(j["query_id"], [])):
                    problems.append(f"{tag}: piece {piece} does not exist")

    # 4. XBRL
    ciks = dict(conn.execute("SELECT ticker, cik FROM documents WHERE cik IS NOT NULL GROUP BY ticker"))
    n_xbrl = 0
    for r in rows:
        for concept, start, end, value in XBRL.findall(r["xbrl_check"]):
            n_xbrl += 1
            tickers = [t for t in r["companies"].split(";") if t in ciks]
            found = conn.execute(
                "SELECT value FROM facts WHERE cik = ? AND concept = ? AND period_end = ? AND "
                "(period_start = ? OR (? IS NULL AND period_start IS NULL))",
                (ciks[tickers[0]], concept.split(":")[1], end, start or None, start or None)).fetchall()
            if not any(abs(v - float(value)) < 0.5 for (v,) in found):
                problems.append(f"{r['id']} XBRL: {concept} {start or ''}..{end} = {value} not in facts "
                                f"(found {[v for (v,) in found]})")

    # 5. leak check
    leak_lines = []
    if "--no-leak" not in sys.argv:
        from check_leakage import THRESHOLD, bge_encoder, find_leaks

        with open(ROOT / "eval" / "queries.csv", encoding="utf-8", newline="") as fh:
            set1 = [e for e in csv.DictReader(fh) if e.get("question_set", "1") == "1"]  # set 2 is merged in too
        encode = bge_encoder("cpu" if "--cpu" in sys.argv else None)
        new = [r["query"] for r in rows]
        for name, others, ids in [("eval q01-q25", [e["query"] for e in set1], [e["id"] for e in set1]),
                                  ("training questions", [t["question"] for t in train_rows],
                                   [t["train_id"] for t in train_rows])]:
            results = find_leaks(new, others, encode)
            for r, res in zip(rows, results):
                if res["reason"]:
                    problems.append(f"{r['id']} leak vs {name} {ids[res['eval_index']]} "
                                    f"({res['reason']}): {r['query']}  ~  {others[res['eval_index']]}")
            kept = [(res["cosine"], r, others[res["eval_index"]], ids[res["eval_index"]])
                    for r, res in zip(rows, results) if not res["reason"]]
            if kept:
                c, r, o, i = max(kept, key=lambda x: x[0])
                leak_lines.append(f"Highest remaining similarity vs {name}: {c:.3f} "
                                  f"({r['id']}: {r['query']}  ~  {i}: {o})  [threshold {THRESHOLD}]")

    # 6. report
    print(f"{len(rows)} draft questions, {sum(len(pieces(r['gold_evidence'])) for r in rows)} evidence pieces, "
          f"{n_judged} judgment rows, {n_xbrl} XBRL checks")
    types = Counter(r["query_type"] for r in rows)
    print("Per type:    " + ", ".join(f"{t} {types[t]}" for t in TYPES))
    comp = Counter(t for r in rows for t in r["companies"].split(";"))
    print("Per company: " + ", ".join(f"{t} {comp[t]}" for t in TICKERS))
    for line in leak_lines:
        print(line)
    if "--review" in sys.argv:
        print(f"Review sheet: {write_review(conn, rows, force='--force' in sys.argv).relative_to(ROOT)}")
    print(f"Problems: {len(problems)}")
    for p in problems:
        print("  " + p)


if __name__ == "__main__":
    main()
