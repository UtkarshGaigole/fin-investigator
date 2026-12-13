"""Score generation runs (eval/answers/<name>/) with eval_answers.py's automatic key-number score.

Usage: python score_runs.py OUT.json NAME [NAME ...]
"""
from __future__ import annotations

import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path("C:/Courses/Projects/NLP/fin-investigator")
LOGS = Path("C:/Users/utkar/AppData/Local/Temp/claude/s/275109552995/scratchpad/g/logs")
sys.path.insert(0, str(ROOT / "scripts"))
import eval_answers as ea  # noqa: E402


def pct(values, q):
    s = sorted(values)
    return s[max(0, min(len(s) - 1, round(q / 100 * len(s) + 0.5) - 1))]


def memory(name: str, model: str) -> dict:
    """Most frequent `ollama ps` line for the model during the run (size, processor), and max GPU memory used."""
    p = LOGS / f"gen_{name}_ps.log"
    if not p.exists():
        return {}
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    rows = [re.split(r"\s{2,}", ln.strip()) for ln in lines if ln.startswith(model + " ")]
    used = [int(m.group(1)) for ln in lines if (m := re.match(r"^(\d+) MiB$", ln.strip()))]
    if not rows:
        return {"gpu_mem_max_mib": max(used) if used else None}
    common = Counter((r[2], r[3]) for r in rows).most_common()
    return {"ollama_size": common[0][0][0], "processor": common[0][0][1], "samples": len(rows),
            "variants": [f"{s} {p} x{n}" for (s, p), n in common], "gpu_mem_max_mib": max(used) if used else None}


def score(name: str) -> dict:
    folder = ROOT / "eval" / "answers" / name
    rows = []
    for q in ea.load_queries():
        a = json.loads((folder / f"{q['id']}.json").read_text(encoding="utf-8"))
        rows.append((q, a))
    model, num_ctx = rows[0][1]["model"], None
    cfg = rows[0][1].get("config") or {}
    num_ctx = cfg.get("num_ctx")
    auto, all_found, false_abst, n_ans, correct_abst, n_un = [], 0, 0, 0, 0, 0
    for q, a in rows:
        if q["query_type"] == "unanswerable":
            n_un += 1
            correct_abst += bool(a["abstain"])
            continue
        n_ans += 1
        false_abst += bool(a["abstain"])
        gold = ea.key_numbers(q["gold_answer"])
        if gold:
            hits = [ea.found(g, ea.key_numbers(a["answer"])) for g in gold]
            auto.append(sum(hits) / len(gold))
            all_found += all(hits)
    lat = [a["latency"]["total_s"] for _, a in rows]
    gen = [a["latency"]["generation_s"] for _, a in rows]
    ptok = [a["tokens"]["prompt"] for _, a in rows if a["tokens"].get("prompt")]
    tps = [a["tokens"]["output_per_s"] for _, a in rows if a["tokens"].get("output_per_s")]
    otok = [a["tokens"]["output"] for _, a in rows if a["tokens"].get("output")]
    flags = [f for _, a in rows for f in a["flags"]]
    return {
        "name": name, "model": model, "config": cfg, "n": len(rows),
        "auto_mean": sum(auto) / len(auto), "auto_n": len(auto), "auto_all_found": all_found,
        "false_abstain": false_abst, "n_answerable": n_ans, "correct_abstain": correct_abst, "n_unanswerable": n_un,
        "decisions": dict(Counter(a["decision"] for _, a in rows)),
        "retried": sum(bool(a["retried"]) for _, a in rows),
        "supported_claims": sum(len(a["facts"]) + len(a["inferences"]) for _, a in rows),
        "rejected_claims": sum(len(a["rejected_claims"]) for _, a in rows),
        "uncertain_claims": sum(len(a["uncertain_claims"]) for _, a in rows),
        "evidence_median": statistics.median(len(a["evidence"]) for _, a in rows),
        "lat_median": statistics.median(lat), "lat_p90": pct(lat, 90), "gen_median": statistics.median(gen),
        "prompt_median": statistics.median(ptok) if ptok else None, "prompt_max": max(ptok) if ptok else None,
        "prompt_tokens": {q["id"]: a["tokens"].get("prompt") for q, a in rows},
        "output_median": statistics.median(otok) if otok else None,
        "tps_median": statistics.median(tps) if tps else None,
        "flag_truncated": sum(f.startswith("prompt may be truncated") for f in flags),
        "json_failures": sum(f.startswith("invalid JSON") for f in flags),
        "call_failures": sum(f.startswith("Ollama call failed") for f in flags),
        "memory": memory(name, model),
    }


def main():
    out = Path(sys.argv[1])
    res = {}
    for name in sys.argv[2:]:
        try:
            res[name] = score(name)
        except Exception as exc:  # a missing / failed run is reported, not fatal
            res[name] = {"name": name, "error": repr(exc)}
    out.write_text(json.dumps(res, indent=2), encoding="utf-8")
    for r in res.values():
        print({k: v for k, v in r.items() if k not in ("prompt_tokens", "config")})


if __name__ == "__main__":
    main()
