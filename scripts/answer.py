"""Answer one question with cited evidence (generation/answer.py) and print it in readable sections.

Usage:  python scripts/answer.py "question" [--model NAME] [--json PATH]
  --model  Ollama model instead of config generation.model
  --json   also save the full result as JSON
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from investigator.config import load_config  # noqa: E402
from investigator.contradiction.nli import NLI  # noqa: E402
from investigator.contradiction.numbers import RecastCheck  # noqa: E402
from investigator.generation.answer import Retriever, answer_question  # noqa: E402
from investigator.store.metadata_store import MetadataStore  # noqa: E402


def show(res) -> None:
    by_id = {e["eid"]: e for e in res.evidence}

    def sources(claim: dict) -> str:
        return "".join(f"\n      [{x}] {by_id[x]['company']} {by_id[x]['form']}, period {by_id[x]['period']}, "
                       f"{by_id[x]['location']}, {by_id[x]['source']}" for x in claim["evidence"]) or \
            "\n      (no valid citation: UNSUPPORTED)"

    print(f"\nQuestion: {res.question}\nModel: {res.model}")
    print(f"\n== Answer\n{res.answer or '(none)'}")
    for title, claims in (("Facts", res.facts), ("Inferences", res.inferences)):
        print(f"\n== {title}")
        for c in claims:
            print(f"  - {c['text']}{sources(c)}")
        if not claims:
            print("  (none)")
    for title, items in (("Conflicts", res.conflicts), ("Explained differences", res.explained_differences)):
        print(f"\n== {title}")
        for it in items:
            why = f" ({it['reason']})" if "reason" in it else ""
            print(f"  - {it['metric']}: {it['label']}{why}\n      [{it['a']['eid']}] {it['a']['text'][:160]}\n"
                  f"        {it['a']['source']}\n      [{it['b']['eid']}] {it['b']['text'][:160]}\n        {it['b']['source']}")
        if not items:
            print("  (none)")
    print("\n== Missing information")
    print("".join(f"  - {m}\n" for m in res.missing).rstrip() or "  (none)")
    print(f"\n== Abstained: {'yes' if res.abstain else 'no'}")
    if res.flags:
        print("== Flags: " + "; ".join(res.flags))
    tok = res.tokens
    print(f"== Tokens: prompt {tok.get('prompt')}, output {tok.get('output')}, "
          f"{tok.get('output_per_s')} output tokens/s")
    lat = res.latency
    print(f"\n== Latency: retrieval {lat['retrieval_s']:.2f}s, generation {lat['generation_s']:.2f}s, "
          f"contradiction {lat['contradiction_s']:.2f}s, total {lat['total_s']:.2f}s")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--model")
    ap.add_argument("--json", type=Path)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = load_config()
    if args.model:
        cfg["generation"]["model"] = args.model
    store = MetadataStore(cfg["paths"]["database"])
    res = answer_question(args.question, cfg, store, Retriever(cfg, store), NLI(), RecastCheck(store.conn).later)
    show(res)
    if args.json:
        args.json.write_text(json.dumps(res.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    store.close()


if __name__ == "__main__":
    main()
