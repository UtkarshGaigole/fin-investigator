# ADR-009 Rule-based query router, and its exposure to the test set

**Status:** accepted, 11 Dec 2026. Code: `src/investigator/retrieval/router.py`.

## Decision
The router reads the question and decides, with fixed rules:
- **Method weights** for weighted RRF: exact terms (quoted text, Item/Note numbers, form names, figures,
  acronyms) give BM25 2 and dense 1; any other question gives BM25 0.5 and dense 1 (`retrieval.router` in the config).
- **Company filter:** company aliases and tickers from `corpus.companies`; "which companies" / "five companies" means no filter.
- **Date filter:** "most recent" / "latest" / "newest" keeps the newest 10-Q (question says "quarter") or 10-K
  of each company and everything filed for a later period; a year keeps documents whose `period_of_report` is
  in that year, and "fiscal" / "FY" also allows the year before.

## Problem: the rules were written with the test set in view
`eval/README.md` says `queries.csv` is never used to tune anything (requirement EV4). The router breaks that:
its rules were designed while reading the 25 test questions and their routing output, and three rules were
changed after seeing a wrong route on a test question.

| Rule change | Test question that showed the problem |
|---|---|
| "current" no longer means "most recent" | q21: "Other **non-current** assets" got a "most recent" filter |
| Company names in capitals are not acronyms | q07, q09: "NVIDIA" counted as an exact term |
| An apostrophe after a letter does not start a quote | q02: "NVIDIA**'s** fiscal 2026 10-K '…'" became one long quote |

Not tuned on the test set: the weights (2/1 and 0.5/1) are first guesses, and `rrf_k` = 60 is the standard value.
Also chosen after comparing results on the test set: `retrieval.bm25.remove_query_stopwords: true`, which the
RRF and router methods use.

## Consequence
The router's scores on `queries.csv` are **in-sample**: they show how well the rules fit these questions, not
how well they generalise. On 11 Dec 2026 the router had the best scores (strict Recall@10 0.667, MRR 0.437,
Complete@10 0.583). Report them as "rules designed with the test set in view". The BM25 and dense
tables do not have this problem. RRF has it only through the stop-word setting.

## What we do from now on
1. The router rules are frozen as of this ADR. A later change needs a question outside `queries.csv` that
   shows the problem.
2. Before the final report, write new held-out questions with different templates, after the router is frozen,
   and report the router on those too. If the scores drop a lot, the rules are overfitted.
