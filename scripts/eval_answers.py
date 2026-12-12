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
  apply  Reads the labels from the sheet (correct = 1, partial = 0.5, everything else 0; correct_abstain = 1) and
         reports human accuracy per question type, the same on answered questions only (with coverage), the
         abstention table, agreement with the automatic score (eval/answer_auto.csv, run `auto` first) and the
         incorrect labels grouped by cause (CAUSE below). Writes eval/answer_human.csv and eval/answer_report.md.

Usage:  python scripts/eval_answers.py auto|sheet|apply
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
HUMAN_CSV = ROOT / "eval" / "answer_human.csv"
REPORT = ROOT / "eval" / "answer_report.md"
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


SCORE = {"correct": 1.0, "partial": 0.5, "incorrect": 0.0, "correct_abstain": 1.0, "wrong_abstain": 0.0,
         "should_have_abstained": 0.0}
CAUSES = ["stale number", "wrong period", "wrong company or metric", "other"]
# Cause of each `incorrect` label, assigned from the reviewer's notes in the sheet (and the answer's sources where
# the note left it open). The second field says why.
CAUSE = {
    "q01": ("stale number", "reporting line (CTO) from the 2024 10-K, gold is the current CIO"),
    "q02": ("stale number", "36,000 employees from the FY2025 10-K instead of 42,000"),
    "q05": ("wrong company or metric", "platform-component suppliers (8-K) instead of wafer foundries"),
    "q06": ("wrong company or metric", "vendor non-trade receivables concentration instead of single-source reliance"),
    "q07": ("other", "incomplete: gaming GPUs only, misses AI-chip / China export controls"),
    "mq02": ("other", "incomplete: neither the FY2026 segment nor the new split"),
    "mq03": ("wrong period", "year-on-year 73% read as the June to September change, so wrong direction"),
    "mq04": ("wrong period", "full-year FY2026 instead of the first nine months"),
    "q30": ("other", "does not answer the question (restructuring % and turnover only)"),
    "q36": ("wrong period", "nine months instead of the July to September quarter"),
    "q40": ("wrong period", "full-year FY2026 buybacks labelled as the average quarter"),
    "q42": ("other", "incomplete: no 9M FY2027 R&D figure, no yes/no"),
    "q43": ("wrong company or metric", "cash-flow add-back line (3,969) instead of the restructuring note total (4,294)"),
    "q44": ("wrong period", "prior-year nine months instead of full-year 2025"),
    "q46": ("other", "incomplete: no reason for the change, no $4,720M reclassification"),
}


def read_labels() -> dict[str, tuple[str, str]]:
    """id -> (label, note) from the sheet; exits if a question has not exactly one ticked box."""
    out, bad = {}, []
    for block in SHEET.read_text(encoding="utf-8").split("\n## ")[1:]:
        qid = block.split()[0]
        ticked = re.findall(r"^- \[x\] (\w+)", block, re.I | re.M)
        note = re.search(r"^Note:(.*)$", block, re.M)
        if len(ticked) != 1 or ticked[0] not in LABELS:
            bad.append(f"{qid}: {ticked}")
            continue
        out[qid] = (ticked[0], note.group(1).strip() if note else "")
    if bad:
        sys.exit("sheet needs exactly one label per question: " + "; ".join(bad))
    return out


def auto_bin(score: float) -> str:
    return "correct" if score == 1 else "incorrect" if score == 0 else "partial"


def cmd_apply(_args) -> None:
    labels = read_labels()
    queries = load_queries()
    missing = [q["id"] for q in queries if q["id"] not in labels]
    if missing:
        sys.exit(f"no label for {', '.join(missing)}")
    auto = {r["id"]: r for r in csv.DictReader(open(AUTO_CSV, newline="", encoding="utf-8"))}
    unk = [qid for qid, (lab, _) in labels.items() if lab == "incorrect" and qid not in CAUSE]
    if unk:
        sys.exit(f"incorrect label without a cause in CAUSE: {', '.join(unk)}")

    rows = []
    for q in queries:
        qid, qtype = q["id"], q["query_type"]
        lab, note = labels[qid]
        off = load(OFFICIAL, qid)
        a = auto[qid]["final"]
        rows.append({"id": qid, "query_type": qtype, "decision": off["decision"], "abstained": off["abstain"],
                     "label": lab, "human": SCORE[lab], "auto": None if a.startswith("n/a") else float(a),
                     "cause": CAUSE[qid][0] if lab == "incorrect" else "", "note": note})
    with open(HUMAN_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows({**r, "auto": "" if r["auto"] is None else r["auto"]} for r in rows)

    out = ["# Answer quality: human labels (Utkarsh) on the official run (qwen3_4b_seed42_run1)", "",
           "Scores: correct = 1, partial = 0.5, incorrect / wrong_abstain / should_have_abstained = 0, "
           "correct_abstain = 1. Generated by `python scripts/eval_answers.py apply`; per question in "
           f"`{HUMAN_CSV.relative_to(ROOT).as_posix()}`.", ""]
    by = defaultdict(list)
    for r in rows:
        by[r["query_type"]].append(r)
    ans = [t for t in TYPES if t != "unanswerable"]

    def mean(xs):
        return sum(xs) / len(xs) if xs else None

    def f2(x):
        return "–" if x is None else f"{x:.2f}"

    out += ["## Human accuracy, and accuracy when answered", "",
            "Accuracy = mean score over all questions of the type (abstaining on an answerable question scores 0). "
            "When answered = mean over the questions whose final answer did not abstain; coverage = answered / n.",
            "", "| question type | n | correct / partial / incorrect | accuracy | accuracy when answered | coverage |",
            "|---|---|---|---|---|---|"]
    allr, alla = [], []
    for t in TYPES:
        rs = by[t]
        if t == "unanswerable":
            acc = mean([r["human"] for r in rs])
            out.append(f"| unanswerable (abstained correctly) | {len(rs)} | – | {f2(acc)} | – | – |")
            continue
        answered = [r for r in rs if not r["abstained"]]
        allr += rs
        alla += answered
        c = [sum(r["label"] == x for r in rs) for x in ("correct", "partial", "incorrect")]
        out.append(f"| {t} | {len(rs)} | {c[0]} / {c[1]} / {c[2]} | {f2(mean([r['human'] for r in rs]))} | "
                   f"{f2(mean([r['human'] for r in answered]))} | {len(answered)}/{len(rs)} |")
    c = [sum(r["label"] == x for r in allr) for x in ("correct", "partial", "incorrect")]
    out.append(f"| **answerable, all** | {len(allr)} | {c[0]} / {c[1]} / {c[2]} | "
               f"**{f2(mean([r['human'] for r in allr]))}** | **{f2(mean([r['human'] for r in alla]))}** | "
               f"**{len(alla)}/{len(allr)}** |")

    out += ["", "## Abstention", "", "| question type | n | abstained | correct_abstain | wrong_abstain | "
            "should_have_abstained |", "|---|---|---|---|---|---|"]
    tot = [0] * 5
    for t in TYPES:
        rs = by[t]
        v = [len(rs), sum(r["abstained"] for r in rs)] + [sum(r["label"] == x for r in rs)
                                                         for x in ("correct_abstain", "wrong_abstain",
                                                                   "should_have_abstained")]
        tot = [a + b for a, b in zip(tot, v)]
        out.append(f"| {t} | " + " | ".join(map(str, v)) + " |")
    out.append("| **all** | " + " | ".join(f"**{x}**" for x in tot) + " |")

    both = [r for r in rows if r["auto"] is not None]
    agree = [r for r in both if auto_bin(r["auto"]) == ("correct" if r["human"] == 1 else
                                                        "incorrect" if r["human"] == 0 else "partial")]
    grid = defaultdict(int)
    for r in both:
        grid[(auto_bin(r["auto"]), r["human"])] += 1
    hs = [1.0, 0.5, 0.0]
    out += ["", "## Agreement: automatic key-number score vs human labels", "",
            f"On the {len(both)} questions with both (answerable questions whose gold answer has numbers, plus "
            "unanswerable ones scored by abstention). Automatic score binned: 1 = correct, 0 = incorrect, "
            "in between = partial.", "",
            f"Exact agreement: **{len(agree)}/{len(both)}**. Mean automatic {mean([r['auto'] for r in both]):.2f} "
            f"vs mean human {mean([r['human'] for r in both]):.2f}.", "",
            "| automatic \\ human | 1 | 0.5 | 0 |", "|---|---|---|---|"]
    for ab in ("correct", "partial", "incorrect"):
        out.append(f"| {ab} | " + " | ".join(str(grid[(ab, h)]) for h in hs) + " |")
    out += ["", "Disagreements:", ""]
    out += [f"- {r['id']} ({r['query_type']}): automatic {r['auto']:.2f}, human {r['label']}"
            + (f" ({r['note']})" if r["note"] else "") for r in both if r not in agree] or ["- none"]

    inc = [r for r in rows if r["label"] == "incorrect"]
    out += ["", "## Incorrect labels by cause", "",
            "Cause assigned from the reviewer's notes (`CAUSE` in `scripts/eval_answers.py`).", "",
            "| cause | count | questions |", "|---|---|---|"]
    for cz in CAUSES:
        ids = [r["id"] for r in inc if r["cause"] == cz]
        out.append(f"| {cz} | {len(ids)} | {', '.join(ids) or '–'} |")
    out.append(f"| **all** | **{len(inc)}** | |")
    out += [""] + [f"- {r['id']} ({r['cause']}): {CAUSE[r['id']][1]}" for r in inc]

    text = "\n".join(out) + "\n"
    REPORT.write_text(text, encoding="utf-8")
    print(text)
    print(f"-> {REPORT.relative_to(ROOT)}, {HUMAN_CSV.relative_to(ROOT)}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["auto", "sheet", "apply"])
    args = ap.parse_args()
    {"auto": cmd_auto, "sheet": cmd_sheet, "apply": cmd_apply}[args.cmd](args)


if __name__ == "__main__":
    main()
