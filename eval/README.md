# Evaluation set (held out)

`queries.csv` is the test set. **It is never used to train or tune anything** (router classifier,
thresholds, chunk size). Training/tuning data lives in `train/` and is written separately, from
different templates, after this file is frozen. That separation is requirement EV4.

**Known exception (ADR-009):** the rule-based router and the stop-word setting were designed with these
questions in view, so their scores here are in-sample. The router is frozen; it must also be scored on
new questions written after the freeze.

## Question mix (50 queries)
| query_type | set 1 | set 2 | total | Tests | Example shape |
|---|---|---|---|---|---|
| exact | 4 | 3 | 7 | exact terminology, BM25 | "What does Intel's 10-K say under 'Item 1C. Cybersecurity'?" |
| semantic | 4 | 4 | 8 | paraphrase, dense retrieval | "How does AMD describe its dependence on outside manufacturers?" |
| temporal | 4 | 4 | 8 | period filtering, fiscal-year handling | "What was NVIDIA's revenue in its most recent fiscal quarter?" |
| relational | 4 | 3 | 7 | entity relationships | "Which corpus companies name TSMC as a supplier?" |
| multi_hop | 4 | 5 | 9 | decomposition, evidence from ≥2 documents | "Did Microsoft's press release revenue match the 10-Q for the same quarter?" |
| contradiction | 3 | 3 | 6 | real conflict vs period/entity/scope/terminology difference | "Apple and Microsoft both report 2024 revenue; are these comparable periods?" |
| unanswerable | 2 | 3 | 5 | abstention | "What was Apple's revenue in fiscal 2030?" |
| **total** | 25 | 25 | 50 | | |

## Columns in queries.csv
- `id`, `query`, `query_type`, `companies` (tickers, `;`-separated)
- `gold_answer`: short reference answer, drafted by AI from the source and verified by me against the filing
  (see the verification protocol below)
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

## Verification protocol (what was done)
Details and dates: `docs/ai_usage_log.md` (rows for `eval/queries.csv`, set 2 and the pooled judgments).
1. **Drafting by AI.** All 50 questions, gold answers and evidence quotes (accession, section/page, short quote)
   were drafted by AI, not written by me.
   - Set 1 (q01–q25, 11 Dec): drafted by Claude in a separate session (21 questions; the 4 multi-step questions
     mq01–mq04 come from the corpus feasibility check).
   - Set 2 (q26–q50, 12 Dec, after the router freeze): drafted by AI from plain-text search of the corpus, without
     the system's retrieval; chunks used as sources of the training questions (`train/query_types.csv`,
     `source_chunk_id`) were excluded; leak checks against set 1 and the training questions (`eval/check_set2.py`:
     cosine similarity > 0.85 or 5+ shared consecutive words = leak; 0 problems). Numbers are cross-checked against the
     XBRL `facts` table in `xbrl_check`.
2. **Automatic check.** Every evidence quote was checked against the corpus (found in a stored chunk of the document
   it names), for set 1 and set 2.
3. **My verification.** I checked every gold answer against the filings: set 1 on 11 Dec, set 2 on 12 Dec
   (`verified_by`, `verified_on`; ticks in `review_set1.md`, `review_set2.md`). The pooled relevance judgments were
   also drafted by AI; those I verified are marked `verified = yes` per row (136 of 225).
4. **No second human checker.** Each gold answer was verified once, by me; no classmate or second-day check.
5. Rule: a gold answer is not edited to match system output; a correction is logged in `notes`.

Sensitivity to the unverified judgments: `python scripts/eval_retrieval.py --verified-only` uses only rows with
`verified = yes`; output and the per-method difference from the official numbers in
`results/retrieval_verified_only.txt`. The official numbers use all rows.

## Generated answers: which run is official
| folder | what | used for |
|---|---|---|
| `answers/qwen3_4b/` | first run, no fixed seed; **frozen, kept unchanged** | source of the 30 hand-labelled verifier claims (`verifier_review.md`, `verifier_claims.csv`) and of the verifier evaluation (`scripts/eval_verifier.py methods`, `errors`) |
| `answers/qwen3_4b_seed42_run1/` | `generation.seed: 42` | **official answer-level results**: abstention (Phase D), retry ablation, answer quality |
| `answers/qwen3_4b_seed42_run2/` | same setting, repeated | reproducibility check: identical to run1 on 50/50 questions, on Ollama 0.40.21 only; on 0.40.22 reruns are not identical to run1 (22/50, `experiments_g.md`) |
| `answers/qwen3_4b_seed42_noretry/` | seed 42, `--no-retry` | retry ablation (against run1) |
| `answers/qwen3_4b_noretry/` | no seed, `--no-retry` | superseded: its comparison with the frozen run mixed the retry effect with run-to-run noise |

Switch (12 Dec): at temperature 0 without a seed, Ollama's output varied between runs (11 of 37 questions that
never retried had the same evidence but different answers), so the frozen run cannot be reproduced. The seed was
fixed (generator and verifier logic unchanged) and seeded run1 became the official source for answer-level
results. The frozen run is kept: the verifier labels refer to its claims and evidence ids.
