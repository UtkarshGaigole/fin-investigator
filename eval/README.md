# Evaluation set (held out)

`queries.csv` is the test set. **It is never used to train or tune anything** (router classifier,
thresholds, chunk size). Training/tuning data lives in `train/` and is written separately, from
different templates, after this file is frozen. That separation is requirement EV4.

**Known exception (ADR-009):** the rule-based router and the stop-word setting were designed with these
questions in view, so their scores here are in-sample. The router is frozen; it must also be scored on
new questions written after the freeze.

## Target mix (55 queries)
| query_type | n | Tests | Example shape |
|---|---|---|---|
| exact | 8 | exact terminology, BM25 | "What does Intel's 10-K say under 'Item 1C. Cybersecurity'?" |
| semantic | 8 | paraphrase, dense retrieval | "How does AMD describe its dependence on outside manufacturers?" |
| temporal | 8 | period filtering, fiscal-year handling | "What was NVIDIA's revenue in its most recent fiscal quarter?" |
| relational | 8 | entity relationships | "Which corpus companies name TSMC as a supplier?" |
| multi_hop | 10 | decomposition, evidence from ≥2 documents | "Did Microsoft's press release revenue match the 10-Q for the same quarter?" |
| contradiction | 8 | real conflict vs period/entity/scope/terminology difference | "Apple and Microsoft both report 2024 revenue; are these comparable periods?" |
| unanswerable | 5 | abstention | "What was Apple's revenue in fiscal 2030?" |

## Columns in queries.csv
- `id`, `query`, `query_type`, `companies` (tickers, `;`-separated)
- `gold_answer`: short reference answer, written by me from the source
- `gold_evidence`: `accession|section or page|short quote` per piece of evidence, `;`-separated
- `verified_by`, `verified_on` (DD-MM-YYYY): who checked the answer against the source, and when
- `notes`
- `confound_label`: contradiction questions of set 2 only: whether the two figures really conflict (`genuine`),
  differ because of a reclassification (`reclassification`), or agree (`none`); empty elsewhere
- `xbrl_check`: `us-gaap:Concept start..end = value` entries (`;`-separated) that cross-check a number against
  the XBRL `facts` table, or `n/a: <reason>`; set 2 only
- `question_set`: `1` = q01–q25 (written first; the router rules saw them, see ADR-009), `2` = q26–q50 (written
  after the router was frozen). `scripts/eval_retrieval.py` reports set 1, set 2 and all questions separately.

`pooled_judgments.csv` has one row per judged chunk (`query_id, chunk_id, accession_or_file, relevant, quote,
reason, judged_by, verified, piece`). `piece` (set 2) says which evidence piece a "yes" chunk counts for
(1 = first piece in `gold_evidence`); empty means the piece of the chunk's company.
Quotes in pooled_judgments.csv are locators for the judged chunk; 89 short quotes were lengthened to ≥ 8 words from the same chunk after verification (12 Dec).

## Verification protocol (independent ground truth)
1. Write the question **before** looking at system output.
2. Find the answer in the filing; record accession, section/page and a short quote.
3. For numbers: cross-check against the XBRL `facts` table (or EDGAR's financial data) and note the concept.
4. Second check on a different day (or by a classmate for ≥10 queries), recorded in `verified_by`.
5. Never edit a gold answer to match system output; if the gold answer was wrong, log the correction in `notes`.

## Generated answers: which run is official
| folder | what | used for |
|---|---|---|
| `answers/qwen3_4b/` | first run, no fixed seed; **frozen, kept unchanged** | source of the 30 hand-labelled verifier claims (`verifier_review.md`, `verifier_claims.csv`) and of the verifier evaluation (`scripts/eval_verifier.py methods`, `errors`) |
| `answers/qwen3_4b_seed42_run1/` | `generation.seed: 42` | **official answer-level results**: abstention (Phase D), retry ablation, answer quality |
| `answers/qwen3_4b_seed42_run2/` | same setting, repeated | reproducibility check: identical to run1 on 50/50 questions |
| `answers/qwen3_4b_seed42_noretry/` | seed 42, `--no-retry` | retry ablation (against run1) |
| `answers/qwen3_4b_noretry/` | no seed, `--no-retry` | superseded: its comparison with the frozen run mixed the retry effect with run-to-run noise |

Switch (12 Dec): at temperature 0 without a seed, Ollama's output varied between runs (11 of 37 questions that
never retried had the same evidence but different answers), so the frozen run cannot be reproduced. The seed was
fixed (generator and verifier logic unchanged) and seeded run1 became the official source for answer-level
results. The frozen run is kept: the verifier labels refer to its claims and evidence ids.
