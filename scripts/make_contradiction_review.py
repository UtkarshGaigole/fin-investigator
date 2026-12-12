"""Write eval/review_contradictions.md: a review sheet for eval/contradiction_pairs_draft.csv.

One section per pair, ordered by label: both statements with company, period, scope, a plain-English document name
(from the documents table), a link (EDGAR source_url; local path and page for PDFs not on EDGAR), the section, words
to find the statement with Ctrl+F, a one-sentence reason for the label and a checkbox. Synthetic pairs show the real
sentence and what was changed. Before writing, every quote is looked up in the chunks of its document; quotes not
found are listed at the top. Refuses to overwrite a sheet with ticked boxes unless --force; --add-new keeps every
existing pair section as it is (ticks, notes) and only adds sections for pairs not yet in the sheet.

After the review: scripts/apply_contradiction_review.py copies the ticks and label corrections into the CSV.

Usage:  python scripts/make_contradiction_review.py [--force | --add-new]
"""
from __future__ import annotations

import csv
import difflib
import re
import sqlite3
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from investigator.config import load_config  # noqa: E402
from investigator.contradiction.numbers import parse_amounts  # noqa: E402

PAIRS = ROOT / "eval" / "contradiction_pairs_draft.csv"
SHEET = ROOT / "eval" / "review_contradictions.md"
ORDER = ["entity", "period", "scope", "terminology", "rounding", "recast", "genuine", "none"]
SHORT = {"AAPL": "Apple", "MSFT": "Microsoft", "NVDA": "NVIDIA", "INTC": "Intel", "AMD": "AMD"}
TABLE_ROW = re.compile(r"([A-Za-z][A-Za-z ,&()/'’-]*?)\s*\|\s*\$?\(?\s*(\d[\d,.]*)")
SECTION = re.compile(r"^## (c\d+) — ", re.M)
TICKED = re.compile(r"^\s*- \[x\] checked", re.I | re.M)  # a ticked checkbox line (not the guide's example)
norm = lambda s: " ".join(s.split())


def long_date(iso: str | None) -> str:
    if not iso:
        return "unknown date"
    d = date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def doc_name(d: dict, period: str) -> str:
    """Plain-English name of a document, e.g. "Apple 10-Q for the quarter ended June 27, 2026 (filed 2026-07-31)"."""
    co, form, filed = SHORT.get(d["ticker"], d["company"]), d["form_type"] or "", d["filing_date"]
    if d["file_format"] == "pdf":
        what = f"{co} {d['doc_type'] or 'document'} (PDF)"
    elif form.startswith("8-K"):
        what = f"{co} press release, {period} results"
    elif form == "10-K/A":
        what = f"{co} 10-K/A (amendment) for the fiscal year ended {long_date(d['period_of_report'])}"
    elif form.startswith("10-K"):
        what = f"{co} 10-K for the fiscal year ended {long_date(d['period_of_report'])}"
    elif form.startswith("10-Q"):
        what = f"{co} 10-Q for the quarter ended {long_date(d['period_of_report'])}"
    else:
        what = f"{co} {form}"
    return f"{what} (filed {filed})"


def search_words(text: str) -> str:
    """5-8 words copied from the statement for Ctrl+F; a table row gives its label plus its first number."""
    row = TABLE_ROW.search(text)  # the first cell of words followed by a number cell
    if row:
        return f"{row.group(1).strip()} {row.group(2)}"
    words = text.split()
    if len(words) <= 8:
        return " ".join(words).rstrip(".,")
    first_num = next((i for i, w in enumerate(words) if re.search(r"\d", w)), 0)
    start = 0 if first_num < 6 else min(first_num - 3, len(words) - 7)
    return " ".join(words[start:start + 7]).rstrip(".,")


def change(a: str, b: str) -> str:
    """What a synthetic statement changed, e.g. "$92.3 → $97.3"."""
    wa, wb = a.split(), b.split()
    out = [f"{' '.join(wa[i1:i2])} → {' '.join(wb[j1:j2])}"
           for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, wa, wb).get_opcodes() if op != "equal"]
    return "; ".join(out) or "nothing"


def why(r: dict) -> str:
    g = r["gold_label"]
    if r["synthetic"] == "yes":
        return f"Synthetic: statement A with one number changed ({change(r['text_a'], r['text_b'])}), so they cannot both be true."
    if g == "entity":
        return f"Different companies ({r['company_a']} vs {r['company_b']}), so the figures describe different things."
    if g == "period":
        return f"Same company, different periods ({r['period_a']} vs {r['period_b']})."
    if g == "scope":
        return f"Same company and period, but A covers {r['scope_a']} and B covers {r['scope_b']}."
    if g == "terminology":
        return ("Same company, period and scope, but the statements use different names or definitions for the "
                "figure (renamed line, net sales vs revenue, GAAP vs non-GAAP).")
    if g == "rounding":
        (x, _), (y, _) = parse_amounts(r["text_a"])[0], parse_amounts(r["text_b"])[0]
        return f"The same figure shown at different precision: {x / 1e9:,.3f} vs {y / 1e9:,.3f} billion USD."
    if g == "recast":
        return "The later filing shows a different figure for the same period and says it recast prior period amounts."
    if g == "genuine":
        return "Same company, period and scope, and the two statements cannot both be true."
    return "Same figure in both documents: no conflict."


def find(conn, quote: str, source: str) -> tuple[dict | None, dict | None]:
    """(document, chunk) of the source accession whose chunk contains the quote; (document, None) if not found."""
    acc = source.removeprefix("synthetic:")
    docs = [dict(r) for r in conn.execute("SELECT * FROM documents WHERE accession = ? ORDER BY file_format = 'pdf', "
                                          "doc_id", (acc,))]
    for d in docs:
        for ch in conn.execute("SELECT * FROM chunks WHERE doc_id = ? ORDER BY chunk_index", (d["doc_id"],)):
            if norm(quote) in norm(ch["text"]):
                return d, dict(ch)
    return (docs[0] if docs else None), None


def statement(conn, r: dict, side: str, not_found: list[str]) -> list[str]:
    text, source = r[f"text_{side}"], r[f"source_{side}"]
    company, period, scope = r[f"company_{side}"], r[f"period_{side}"], r[f"scope_{side}"]
    synthetic = side == "b" and r["synthetic"] == "yes"
    d, ch = find(conn, r["text_a"] if synthetic else text, source)
    if ch is None:
        not_found.append(f"{r['pair_id']} statement {side.upper()}")
    head = f"**Statement {side.upper()}**" + (" — SYNTHETIC (not in any filing)" if synthetic else "")
    out = [head, f"> {text}",
           f"- Company: {SHORT.get(company, company)} ({company}) · Period: {period} · Scope: {scope}"]
    if synthetic:
        return out + [f"- Made from statement A by changing: {change(r['text_a'], text)}. "
                      "Only statement A needs checking.", ""]
    if d is None:
        return out + [f"- Document: not in the database (accession {source})", ""]
    if d["file_format"] == "pdf" and "sec.gov" not in (d["source_url"] or ""):
        local = Path(d["source_path"])
        local = local.relative_to(ROOT).as_posix() if local.is_relative_to(ROOT) else local.as_posix()
        link = f"local file `{local}`" + (f", page {ch['page']}" if ch and ch.get("page") else "")
    else:
        link = f"[open filing]({d['source_url']})"
    section = (ch or {}).get("section") or "not recorded"
    return out + [f"- Document: {doc_name(d, period)}", f"- Link: {link}  ·  Section: {section}",
                  f'- Search for: "{search_words(text)}"', ""]


def existing_sections(text: str) -> dict[str, str]:
    """{pair_id: its section, verbatim} of a sheet."""
    starts = list(SECTION.finditer(text))
    return {m.group(1): text[m.start():nxt.start() if nxt else len(text)].rstrip("\n") + "\n"
            for m, nxt in zip(starts, starts[1:] + [None])}


def main() -> None:
    force, add_new = "--force" in sys.argv, "--add-new" in sys.argv
    old = existing_sections(SHEET.read_text(encoding="utf-8")) if add_new and SHEET.exists() else {}
    if not (force or add_new) and SHEET.exists() and TICKED.search(SHEET.read_text(encoding="utf-8")):
        sys.exit(f"{SHEET.name} has ticked boxes; not overwritten (use --add-new to add pairs, or --force)")
    cfg = load_config()
    conn = sqlite3.connect(f"file:{ROOT / cfg['paths']['database']}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    with open(PAIRS, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    rows.sort(key=lambda r: (ORDER.index(r["gold_label"]) if r["gold_label"] in ORDER else len(ORDER),
                             r["synthetic"] == "yes", r["pair_id"]))
    not_found: list[str] = []
    body = []
    for r in rows:
        if r["pair_id"] in old:
            body.append(old[r["pair_id"]])
            continue
        kind = "SYNTHETIC" if r["synthetic"] == "yes" else "real"
        body += [f"## {r['pair_id']} — gold label: {r['gold_label']}   ({kind})", ""]
        body += statement(conn, r, "a", not_found) + statement(conn, r, "b", not_found)
        body += [f"**Why this label:** {why(r)}", "", "- [ ] checked", ""]
    counts = Counter(r["gold_label"] for r in rows)
    synth = sum(r["synthetic"] == "yes" for r in rows)
    head = ["# Contradiction pairs: review sheet", "",
            f"AI-drafted pairs from `eval/contradiction_pairs_draft.csv`: {len(rows)} pairs, {len(rows) - synth} real, "
            f"{synth} synthetic.", "",
            "**How to check a pair:** open the link, press Ctrl+F and paste the \"Search for\" words (for a table row: search the row label, the number is in that row), compare the quote, "
            "company, period and scope, then decide the label. Tick `- [x] checked` when the pair is right. If the "
            "label is wrong, add a line `Correct label: <label>` anywhere in the pair's section, and tick it too. "
            "Then run `python scripts/apply_contradiction_review.py`.", "",
            "**Label order** (the first that applies wins): entity (different company) → period (different period) → "
            "scope (consolidated vs a segment or region, or two different parts) → terminology (the same metric under a different name or basis, such as GAAP vs non-GAAP or a renamed line, "
            "where the values differ beyond rounding) "
            "→ rounding (same figure, different precision) → recast (later filing restates it) → genuine (a real "
            "conflict) → none (no conflict). Different metrics (e.g. operating income vs net income) → none. Same value at different precision → rounding, even if the names differ.", "",
            "**Pairs per label:** " + ", ".join(f"{g} {counts[g]}" for g in ORDER if counts[g]), ""]
    if not_found:
        head += ["## NOT FOUND, check first", "", *[f"- {x}" for x in not_found], ""]
    SHEET.write_text("\n".join(head + body), encoding="utf-8")
    print(f"{SHEET.relative_to(ROOT)}: {len(rows)} pairs ({len(rows) - len(old)} new sections), "
          f"{len(not_found)} quotes not found")


if __name__ == "__main__":
    main()
