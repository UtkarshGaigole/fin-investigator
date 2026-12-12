"""Answer-quality evaluation (no change to generator or verifier).

  auto   Automatic key-number recall. Key numbers come from the gold answer in eval/queries.csv (money normalised to
         USD via million/billion/M/B, percentages kept apart; years, dates, day counts, form names and Item/Note
         numbers skipped). Recall = share of key numbers found in the answer text within 0.5% (a number written
         without a unit on one side may match the other side times 1e6 or 1e9). Unanswerable questions: correct
         (1) if the variant abstained. Questions whose gold answer has no number: "n/a (human only)".
         Variants: final  = official run, verified answer (qwen3_4b_seed42_run1, field answer)
                   draft  = the same run's draft_answer (the model's own answer, no verifier filtering; on
                            retried questions this is the post-retry draft)
                   basic  = basic RAG baseline (basic_rag_seed42, scripts/basic_rag.py)
         Writes eval/answer_auto.csv (one row per question) and prints per variant and per question type.
  sheet  Writes the human sheet eval/answer_review.md for the official run (no automatic score shown).
         Refuses to overwrite a sheet that already has labels.

Usage:  python scripts/eval_answers.py auto|sheet
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUERIES = ROOT / "eval" / "queries.csv"
AUTO_CSV = ROOT / "eval" / "answer_auto.csv"
SHEET = ROOT / "eval" / "answer_review.md"
OFFICIAL = ROOT / "eval" / "answers" / "qwen3_4b_seed42_run1"
BASIC = ROOT / "eval" / "answers" / "basic_rag_seed42"
TOL = 0.005
TYPES = ["exact", "semantic", "temporal", "relational", "multi_hop", "contradiction", "unanswerable"]
LABELS = ["correct", "partial", "incorrect", "correct_abstain", "wrong_abstain", "should_have_abstained"]

MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
NUM = re.compile(r"(?<![\w.$-])(\$\s?)?(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?"
                 r"(?:\s*(%|percent\b|billion\b|million\b|bn\b|[MB](?![A-Za-z])))?")
SCALE = {"billion": 1e9, "bn": 1e9, "b": 1e9, "million": 1e6, "m": 1e6}


def key_numbers(text: str) -> list[tuple[float, str, bool]]:
    """(value, kind 'pct'|'num', scaled) for each number in the text, deduplicated, in order."""
    out = []
    for m in NUM.finditer(text):
        dollar, whole, dec, unit = m.group(1), m.group(2), m.group(3) or "", (m.group(4) or "").lower()
        before, after = text[:m.start()].lower(), text[m.end():].lower()
        if re.search(r"(?:note|item|section|part|form|microsoft)\s*$", before) or re.search(MONTH + r"\s*$", before):
            continue  # Note 16, Item 1C, Oct 25, Microsoft 365 (a product name)
        if not unit and re.match(r"\s*(?:-[kq]|months?\b|weeks?\b|days?\b)|[a-wyz]", after):
            continue  # 10-K, 9 months, 180 days, 1C (but 8.7x is kept)
        v = float(whole.replace(",", "") + dec)
        if not (dollar or unit or dec or "," in whole) and 1990 <= v <= 2039:
            continue  # a year
        kind = "pct" if unit in ("%", "percent") else "num"
        scaled = unit in SCALE
        item = (v * SCALE.get(unit, 1), kind, scaled)
        if item not in out:
            out.append(item)
    return out


def close(a: float, b: float) -> bool:
    return abs(a - b) <= TOL * abs(b) if b else a == 0


def found(g: tuple[float, str, bool], answer_nums: list[tuple[float, str, bool]]) -> bool:
    gv, gk, gs = g
    for av, ak, as_ in answer_nums:
        if gk == "pct" or ak == "pct":
            if gk == ak and close(av, gv):
                return True
            continue
        if gs == as_:
            if close(av, gv):
                return True
        elif gs:  # gold scaled, answer bare (e.g. a table figure "115,844")
            if any(close(av * s, gv) for s in (1e6, 1e9)):
                return True
        elif any(close(av, gv * s) for s in (1e6, 1e9)):
            return True
    return False


def load_queries() -> list[dict]:
    with open(QUERIES, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load(folder: Path, qid: str) -> dict:
    return json.loads((folder / f"{qid}.json").read_text(encoding="utf-8"))


def variants(qid: str) -> dict[str, tuple[str, bool]]:
    """variant -> (answer text, abstained)."""
    off, base = load(OFFICIAL, qid), load(BASIC, qid)
    model_abstained = any(r == "the model abstained" for r in off["decision_reasons"]) or not off["draft_answer"]
    return {"final": (off["answer"], off["abstain"]),
            "draft": (off["draft_answer"], model_abstained),
            "basic": (base["answer"], base["abstain"])}


def fmt_num(n: tuple[float, str, bool]) -> str:
    v, k, s = n
    if k == "pct":
        return f"{v:g}%"
    return f"{v / 1e6:,.6g}M" if s else f"{v:,.6g}"


def cmd_auto(_args) -> None:
    rows, agg = [], defaultdict(list)  # (variant, type) -> scores
    answered = defaultdict(list)  # (variant, type) -> scores of scored questions the variant did not abstain on
    abst = defaultdict(lambda: [0, 0])  # (variant, type) -> [abstained, n] on answerable questions
    for q in load_queries():
        qid, qtype = q["id"], q["query_type"]
        gold = key_numbers(q["gold_answer"])
        row = {"id": qid, "query_type": qtype, "key_numbers": "; ".join(map(fmt_num, gold))}
        for name, (text, abstained) in variants(qid).items():
            if qtype == "unanswerable":
                score = 1.0 if abstained else 0.0
                row[name] = f"{score:.0f}"
                row[f"{name}_found"] = "abstained" if abstained else "answered"
            else:
                abst[(name, qtype)][0] += abstained
                abst[(name, qtype)][1] += 1
                if not gold:
                    row[name], row[f"{name}_found"] = "n/a (human only)", ""
                    continue
                hits = [found(g, key_numbers(text)) for g in gold]
                score = sum(hits) / len(gold)
                row[name] = f"{score:.2f}"
                row[f"{name}_found"] = f"{sum(hits)}/{len(gold)}"
                if not abstained:
                    answered[(name, qtype)].append(score)
            agg[(name, qtype)].append(score)
        rows.append(row)

    fields = ["id", "query_type", "key_numbers"] + [f"{v}{s}" for v in ("final", "draft", "basic")
                                                    for s in ("", "_found")]
    with open(AUTO_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    names = {"final": "official final (verified)", "draft": "official draft (no verifier)",
             "basic": "basic RAG (dense top 8)"}
    print("Key-number recall (mean over questions whose gold answer has numbers); unanswerable = abstention rate.\n")
    print("| question type | scored / n | " + " | ".join(names.values()) + " |")
    print("|---|---|" + "---|" * len(names))
    n_type = defaultdict(int)
    for q in load_queries():
        n_type[q["query_type"]] += 1
    for t in TYPES:
        k = len(agg[("final", t)])
        cells = [f"{sum(agg[(v, t)]) / k:.2f}" if k else "–" for v in names]
        print(f"| {t}{' (abstained)' if t == 'unanswerable' else ''} | {k} / {n_type[t]} | " + " | ".join(cells) + " |")
    ans = [t for t in TYPES if t != "unanswerable"]
    allscores = {v: [s for t in ans for s in agg[(v, t)]] for v in names}
    k = len(allscores["final"])
    print(f"| **answerable, all** | {k} / {sum(n_type[t] for t in ans)} | "
          + " | ".join(f"**{sum(allscores[v]) / k:.2f}**" for v in names) + " |")
    print("\nAll key numbers found (share of scored answerable questions): "
          + ", ".join(f"{v} {sum(s == 1 for s in allscores[v])}/{k}" for v in names))
    print("Abstained on answerable questions: "
          + ", ".join(f"{v} {sum(abst[(v, t)][0] for t in ans)}/{sum(abst[(v, t)][1] for t in ans)}" for v in names))

    print("\nKey-number recall on answered questions only (scored answerable questions the variant did not abstain "
          "on); cell = recall (answered / scored).\n")
    print("| question type | " + " | ".join(names.values()) + " |")
    print("|---|" + "---|" * len(names))

    def cell(scores: list[float], n: int) -> str:
        return f"{sum(scores) / len(scores):.2f} ({len(scores)}/{n})" if scores else f"– (0/{n})"

    for t in ans:
        n = len(agg[("final", t)])
        if n:
            print(f"| {t} | " + " | ".join(cell(answered[(v, t)], n) for v in names) + " |")
    print("| **answerable, all** | " + " | ".join(
        "**" + cell([s for t in ans for s in answered[(v, t)]], k) + "**" for v in names) + " |")
    na = [r["id"] for r in rows if r["final"] == "n/a (human only)"]
    print(f"n/a (human only), gold has no number: {len(na)} ({', '.join(na)})")
    print(f"\nper question -> {AUTO_CSV.relative_to(ROOT)}")


def claim_lines(claims: list[dict], with_reasons: bool) -> list[str]:
    lines = []
    for c in claims:
        srcs = list(dict.fromkeys(c.get("sources", [])))
        line = f"- ({c['type']}, {', '.join(c['evidence']) or 'no valid citation'}) {c['text']}"
        if srcs:
            line += "\n  - sources: " + "; ".join(srcs)
        if with_reasons and c.get("reasons"):
            line += "\n  - verifier: " + "; ".join(c["reasons"])
        lines.append(line)
    return lines or ["- none"]


def cmd_sheet(_args) -> None:
    if SHEET.exists() and re.search(r"- \[x\]", SHEET.read_text(encoding="utf-8"), re.I):
        sys.exit(f"{SHEET.name} already holds labels; not overwriting")
    out = ["# Answer review: official run (qwen3_4b_seed42_run1), 50 questions", "",
           "**Labelling rule:** judge the final answer against the gold answer. A wrong period or a stale number "
           "= incorrect.", "",
           "Tick exactly one box per question (`- [x]`):", "",
           "- **correct**: matches the gold answer",
           "- **partial**: right but incomplete, or one detail wrong",
           "- **incorrect**: wrong answer (including a wrong period or a stale number)",
           "- **correct_abstain**: abstained, and the question is unanswerable",
           "- **wrong_abstain**: abstained although the answer was in the corpus",
           "- **should_have_abstained**: answered a question that is unanswerable", "",
           "The final answer is rebuilt from the supported claims; rejected and uncertain claims were removed by "
           "the verifier. `Note:` is optional.", ""]
    for q in load_queries():
        a = load(OFFICIAL, q["id"])
        out += ["---", "", f"## {q['id']} ({q['query_type']})", "",
                f"**Question:** {q['query']}", "", f"**Gold answer:** {q['gold_answer']}", "",
                f"**Decision:** {a['decision']}" + (f" ({'; '.join(a['decision_reasons'])})"
                                                     if a["decision_reasons"] else ""), "",
                f"**Final answer:** {a['answer']}", "",
                "**Supported claims:**", *claim_lines(a["facts"] + a["inferences"], False), "",
                "**Rejected claims:**", *claim_lines(a["rejected_claims"], True), ""]
        if a["uncertain_claims"]:
            out += ["**Uncertain claims (also removed):**", *claim_lines(a["uncertain_claims"], True), ""]
        out += [f"- [ ] {lab}" for lab in LABELS] + ["", "Note:", ""]
    SHEET.write_text("\n".join(out), encoding="utf-8")
    print(f"sheet -> {SHEET.relative_to(ROOT)}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["auto", "sheet"])
    args = ap.parse_args()
    {"auto": cmd_auto, "sheet": cmd_sheet}[args.cmd](args)


if __name__ == "__main__":
    main()
