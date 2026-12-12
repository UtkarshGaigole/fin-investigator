"""Answer one question with cited evidence (generation/answer.py) and print it in readable sections.

Usage:  python scripts/answer.py "question" [--model NAME] [--json PATH] [--no-verify]
  --model      Ollama model instead of config generation.model
  --no-verify  skip the verifier (all generated claims shown as facts / inferences)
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
    verified = res.decision is not None
    print(f"\n== Answer\n{res.answer or '(none)'}")
    if verified and res.draft_answer != res.answer:
        print(f"\n== Draft answer (model, before verification)\n{res.draft_answer}")
    def scored(c: dict) -> str:
        lines = c.get("contradiction_scored", [])
        return (f"\n      contradiction {c['contradiction']:.2f} on {len(lines)} line(s)"
                + "".join(f"\n        | {x[:140]}" for x in lines[:3]) + ("\n        | ..." if len(lines) > 3 else ""))

    for title, claims in (("Supported facts" if verified else "Facts", res.facts),
                          ("Supported inferences" if verified else "Inferences", res.inferences)):
        print(f"\n== {title}")
        for c in claims:
            why = f"\n      verifier: {'; '.join(c['reasons'])}{scored(c)}" if verified else ""
            print(f"  - {c['text']}{sources(c)}{why}")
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
    if verified:
        for title, claims in (("Uncertain claims", res.uncertain_claims), ("Rejected claims", res.rejected_claims)):
            print(f"\n== {title}")
            for c in claims:
                print(f"  - [{c['type']}] {c['text']}{sources(c)}\n      reason: {'; '.join(c['reasons'])}{scored(c)}")
            if not claims:
                print("  (none)")
    print("\n== Missing information")
    print("".join(f"  - {m}\n" for m in res.missing).rstrip() or "  (none)")
    print(f"\n== Abstained: {'yes' if res.abstain else 'no'}")
    if verified:
        print(f"== Decision: {res.decision}" + (" (after 1 retry round)" if res.retried else "")
              + "".join(f"\n   - {r}" for r in res.decision_reasons))
    if res.flags:
        print("== Flags: " + "; ".join(res.flags))
    tok = res.tokens
    print(f"== Tokens: prompt {tok.get('prompt')}, output {tok.get('output')}, "
          f"{tok.get('output_per_s')} output tokens/s")
    lat = res.latency
    print(f"\n== Latency: retrieval {lat['retrieval_s']:.2f}s, generation {lat['generation_s']:.2f}s, "
          f"verifier {lat['verifier_s']:.2f}s, retry {lat['retry_s']:.2f}s, contradiction {lat['contradiction_s']:.2f}s, "
          f"total {lat['total_s']:.2f}s")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--model")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--no-verify", action="store_true")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = load_config()
    if args.model:
        cfg["generation"]["model"] = args.model
    store = MetadataStore(cfg["paths"]["database"])
    res = answer_question(args.question, cfg, store, Retriever(cfg, store), NLI(), RecastCheck(store.conn).later,
                          verify=not args.no_verify)
    show(res)
    if args.json:
        args.json.write_text(json.dumps(res.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    store.close()


if __name__ == "__main__":
    main()
