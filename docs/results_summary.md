# Results summary

Every measured result of the project in one place. No new runs were made for this file: each number is copied from
the file named under its table, or computed from saved outputs (marked *computed from …*).

**Conventions**

- **Post-hoc** = the setting or rule was chosen or changed *after* seeing results on the evaluation questions, so the
  number is optimistic. Marked **[post-hoc]**.
- **In-sample** = rules written while reading those questions (ADR-009). Marked **[in-sample]**.
- Strict scoring: a gold chunk must come from the listed filing. Lenient: any document of the same company.
- R@10 = Recall@10 (question found if any gold chunk is in the top 10), MRR = mean reciprocal rank, EvR@10 = share of
  a question's evidence pieces in the top 10, C@10 (Complete@10) = share of questions with every piece found.
- One question is worth 0.042 (24 questions), 0.021 (48), 0.036 (28) or 0.022 (45). Most differences below are one
  or two questions.
- p90 latency = the 46th of the 50 sorted per-question times (nearest rank). Medians are over all 50 questions.
- *Session log* as a source means the number was printed by the script on the stated date and recorded in the
  development session; the script in its current form prints only the latest configuration.

Experiment ids EXP-001 … EXP-009 were not written in the repository before; they are assigned here in
chronological order (EXP-007 = query classifier).

---

## 1. Corpus

| | value | when |
|---|---|---|
| Companies | 5 (AAPL, MSFT, NVDA, INTC, AMD) | |
| Documents | **62**: 51 HTML (10 × 10-K, 1 × 10-K/A, 20 × 10-Q, 20 × 8-K EX-99.1 press releases), 6 annual-report PDFs, 5 XBRL companyfacts JSON | final store |
| Documents per company | AAPL 12, AMD 13, INTC 12, MSFT 13, NVDA 12 | final store |
| Chunks (250 words, 50 overlap) | **7,772** (7,715 before the AMD 10-K/A was added) | final store |
| XBRL facts | **139,104** | final store |
| Chunks over bge-small's 512-token limit | 56 of 7,715 (0.7%) | 11 Dec |
| Entities (spaCy, 57 text documents) | 116,254: ORG 37,405, DATE 34,678, MONEY 22,281, GPE 10,938, PERCENT 8,918, PRODUCT 2,034 | 12 Dec |
| Relations | 1,911: reports 1,569, acquires 188, partners_with 154 (1,428 with the subject taken from document metadata) | 12 Dec |
| Near-duplicate pairs | 9 document pairs, 1,021 chunk pairs | 12 Dec |
| Restatement candidate groups (XBRL) | 67: 47 material, 13 rounding, 7 sign_flip (before the 10-K/A was ingested) | 11 Dec |
| Day-1 store (before PDFs and the 10-K/A) | 55 documents, 5,833 chunks, 139,104 facts | 10 Dec |

Sources: `data/processed/investigator.db` (read-only counts, 13 Dec); `scripts/inspect_store.py`; `docs/ai_usage_log.md`
(Day-1 and NER rows); `docs/adr/ADR-004-text-extraction-and-chunking.md` (known limitations).

**Text-extraction measurements** (ADR-004, ADR-008)

| measurement | value |
|---|---|
| Glued words in the MSFT annual-report PDF (18+ letter tokens per 1,000) | 65.2 → **0.1** with `x_tolerance=2` (7 settings compared, table in ADR-008) |
| Intel PDF fake-bold fix v2 (pages 25–32) | 0 doubled words; real "ll" kept (tolerance 1.5 pt; 2.0 pt deleted real letters) |
| Chunks without a section heading | Intel causes 95% (10-K) / 91% (10-Q); without Intel 2.0% / 2.4% (front matter) |
| Table-heavy HTML chunks that start mid-table | 743 of 1,484; ≥ 101 contain no year |

## 2. Evaluation data

| item | value | source |
|---|---|---|
| Evaluation questions | 50 (set 1: q01–q25 incl. mq01–mq04; set 2: q26–q50); exact 7, semantic 8, temporal 8, relational 7, multi_hop 9, contradiction 6, unanswerable 5 | `eval/queries.csv` |
| Questions with gold evidence | 48 (24 per set) | `eval/queries.csv` |
| Gold answers checked by the author | 50 / 50 (`verified_by`) | `eval/queries.csv`, `eval/review_set1.md`, `eval/review_set2.md` |
| Pooled relevance judgments | 225 rows (113 set 1, 112 set 2); author-verified 136; set 1: 36 of 38 "yes" and 60 of 75 "no" verified; set 2: 40 of 112 (all "yes") | `eval/pooled_judgments.csv`, `docs/ai_usage_log.md` |
| Training questions (question-type classifier) | 420 (60 per type), 29 of 449 removed by the leak check, highest remaining similarity 0.848 | `train/README.md` |
| Human check of training labels | 70 labels: agreement 92.9%, Cohen's kappa 0.92, weakest type semantic | `train/README.md` |
| Contradiction pairs | 46: 38 real, 8 synthetic; all 38 real verified | `eval/contradiction_pairs_draft.csv` |

---

## 3. Retrieval

**Saved outputs (re-run 13 Dec, commit 5d769ce, current store of 7,772 chunks and current judgments):** one run of
`python scripts/eval_retrieval.py`, one file per configuration in `eval/results/`, each with strict and lenient
tables for set 1, set 2 and all: `retrieval_bm25.txt` (stop words kept), `retrieval_bm25_nostop.txt`,
`retrieval_dense.txt`, `retrieval_rrf.txt`, `retrieval_router_frozen.txt` (official), `retrieval_router_fixed.txt`,
`retrieval_router_fixed_tfidf.txt`, `retrieval_router_fixed_tfidf_facts.txt`, `retrieval_multistep.txt` (with the
Complete@10 ablation). They reproduce every score of EXP-005 (with judgments), EXP-006, EXP-008 and EXP-009. The
script always applies the hand judgments, so the tables of EXP-001 to EXP-004 (before the judgments, 7,715 chunks)
are not reproduced by it and stay session-log values. Per-question times differ between runs (see §12).

### EXP-001 BM25 baseline (from scratch; k1 1.5, b 0.75; stop words kept) — set 1, 24 questions, 11 Dec

| type | n | R@10 | MRR | EvR@10 | C@10 |
|---|---|---|---|---|---|
| exact | 4 | 0.750 | 0.458 | 0.750 | 0.750 |
| semantic | 4 | 0.000 | 0.000 | 0.000 | 0.000 |
| temporal | 4 | 0.500 | 0.375 | 0.500 | 0.500 |
| relational | 4 | 0.250 | 0.125 | 0.167 | 0.000 |
| multi_hop | 4 | 0.250 | 0.025 | 0.083 | 0.000 |
| contradiction | 3 | 0.000 | 0.000 | 0.000 | 0.000 |
| unanswerable | 1 | 0.000 | 0.000 | 0.000 | 0.000 |
| **all (strict)** | 24 | **0.292** | **0.164** | 0.250 | 0.208 |
| all (lenient) | 24 | 0.375 | 0.261 | | |

Source: session log 11 Dec (`scripts/eval_retrieval.py`); headline in `docs/ai_usage_log.md`. Index build 1.0–1.1 s,
13 MB, load 0.3 s, 3–10 ms per question. Test: worked 3-chunk example 0.5192 / 1.6293, same ranking as `rank_bm25`.

### EXP-002 Query stop-word removal (BM25) — set 1, 11 Dec **[in-sample: setting chosen after this comparison, ADR-009]**

| all 24 | R@10 | MRR | EvR@10 | C@10 | lenient R@10 / MRR |
|---|---|---|---|---|---|
| stop words kept | 0.292 | 0.164 | 0.250 | 0.208 | 0.375 / 0.261 |
| **stop words removed** | **0.375** | **0.208** | 0.306 | 0.250 | 0.417 / 0.251 |

Per type with removal: exact 0.75 → 1.00, relational 0.25 → 0.50, contradiction 0 → 0.33, multi_hop 0.25 → 0.
Source: session log 11 Dec; `docs/ai_usage_log.md` (0.292 → 0.375).

### EXP-003 Dense retrieval (bge-small-en-v1.5, exact search) — set 1, 11 Dec

| type | BM25 | BM25, stop words removed | dense |
|---|---|---|---|
| exact | 0.750 / 0.458 | 1.000 / 0.442 | 0.750 / 0.411 |
| semantic | 0.000 / 0.000 | 0.000 / 0.000 | 0.250 / 0.036 |
| temporal | 0.500 / 0.375 | 0.500 / 0.500 | 0.500 / 0.333 |
| relational | 0.250 / 0.125 | 0.500 / 0.278 | 0.750 / 0.271 |
| multi_hop | 0.250 / 0.025 | 0.000 / 0.000 | 0.000 / 0.000 |
| contradiction | 0.000 / 0.000 | 0.333 / 0.042 | 1.000 / 0.417 |
| **all, strict R@10 / MRR** | 0.292 / 0.164 | 0.375 / 0.208 | **0.500 / 0.227** |
| all, lenient | 0.375 / 0.261 | 0.417 / 0.251 | 0.542 / 0.300 |

Dense EvR@10 0.410, C@10 0.333.

| GPU vs CPU (7,715 chunks encoded from zero) | GPU (RTX 5050 Laptop) | CPU (32 threads) |
|---|---|---|
| encode all chunks | 78.0 s (99 chunks/s) | 528.1 s (15 chunks/s) |
| model load and rest | 10.8 s | 30.8 s |
| per question (index loaded from file) | 11 ms | 17 ms |
| R@10 / MRR | 0.500 / 0.227 | 0.500 / 0.227 (identical rankings) |

Source: session log 11 Dec; `docs/ai_usage_log.md` (78 s vs 528 s).

### EXP-004 RRF (k = 60) and rule-based router — set 1, before hand judgments, 11 Dec **[router: in-sample]**

| method | strict R@10 / MRR | lenient R@10 / MRR | per question |
|---|---|---|---|
| BM25 | 0.292 / 0.164 | 0.375 / 0.261 | 9 ms |
| BM25, stop words removed | 0.375 / 0.208 | 0.417 / 0.251 | 3 ms |
| dense | 0.500 / 0.227 | 0.542 / 0.300 | 14 ms |
| RRF (BM25 + dense, equal weights) | 0.375 / 0.205 | 0.542 / 0.317 | 24 ms |
| **router** | **0.542 / 0.242** | **0.667 / 0.352** | 18 ms |

Source: session log 11 Dec.

### EXP-005 Pooled hand judgments (8 questions, 113 chunks) — set 1, 11 Dec

| method (all 24, strict) | before | with judgments | C@10 with judgments |
|---|---|---|---|
| BM25 | 0.292 / 0.164 | 0.333 / 0.206 | 0.208 |
| BM25, stop words removed | 0.375 / 0.208 | 0.375 / 0.245 | 0.250 |
| dense | 0.500 / 0.227 | 0.625 / 0.399 | 0.417 |
| RRF | 0.375 / 0.205 | 0.542 / 0.324 | 0.417 |
| router | 0.542 / 0.242 | 0.667 / 0.412 | 0.500 |

Then stop-word removal was switched on for the hybrid methods **[in-sample]**: RRF strict R@10 0.542 → 0.583; router
R@10 0.667, MRR 0.437, C@10 0.500 → 0.583 (the frozen official router result of ADR-009; lenient R@10 0.750).
Source: session log 11 Dec; `docs/adr/ADR-009-query-router-test-set-exposure.md`; `docs/ai_usage_log.md` (corrections).
"With judgments" columns and the stop-word / router values: set-1 tables of `eval/results/retrieval_{bm25,bm25_nostop,dense,rrf,router_frozen}.txt`.

### EXP-006 Held-out question set 2 (written after the router was frozen) — 12 Dec

Strict R@10 / MRR, 24 questions per set:

| method | set 1 **[in-sample for router]** | set 2 (held out) |
|---|---|---|
| BM25, stop words removed | 0.375 / 0.245 | 0.375 / 0.281 |
| dense | 0.625 / 0.399 | 0.542 / 0.298 |
| RRF | 0.583 / 0.400 | 0.458 / 0.276 |
| router (frozen + rules, official) | 0.667 / 0.437 | **0.542 / 0.325** |

Router, all three groupings:

| router frozen + rules | R@10 | MRR | EvR@10 | C@10 |
|---|---|---|---|---|
| strict, set 1 | 0.667 | 0.437 | 0.632 | 0.583 |
| strict, set 2 | 0.542 | 0.325 | 0.493 | 0.458 |
| strict, all 48 | 0.604 | 0.381 | 0.562 | 0.521 |
| lenient, set 1 | 0.750 | 0.493 | 0.667 | 0.583 |
| lenient, set 2 | 0.542 | 0.325 | 0.493 | 0.458 |
| lenient, all 48 | 0.646 | 0.409 | 0.580 | 0.521 |

Set 2's lenient scores equal its strict scores for every method (its judgments already include the other filings).
multi_hop is the weakest type (set 2 C@10 0.200). Source: session log 12 Dec; saved in
`eval/results/retrieval_{bm25_nostop,dense,rrf,router_frozen}.txt`.

### EXP-007 Question-type classifier — test = the 25 set-1 questions, validation = 84 training questions, 12 Dec

| model (mean ± sd over seeds 42, 43, 44) | training time | validation macro-F1 | test accuracy | test macro-F1 |
|---|---|---|---|---|
| **TF-IDF + logistic regression** | 0.02 s | 0.767 ± 0.000 | **0.800** ± 0.000 | **0.797** ± 0.000 |
| DistilBERT (≤ 20 epochs, lr 5e-5, warm-up 10%, early stop 5) | 13 s | 0.868 ± 0.011 | 0.547 ± 0.046 | 0.550 ± 0.048 |
| bge-small fine-tuned (same settings) | 8 s | **0.908** ± 0.018 | 0.533 ± 0.046 | 0.547 ± 0.039 |

- First DistilBERT setting (4 epochs, lr 2e-5): validation macro-F1 0.746, test accuracy 0.400 / macro-F1 0.402.
- Saved model (selected by validation only): bge-small, seed 43, epoch 5, validation macro-F1 0.927 (`models/query_type/`).
- Encoders call most temporal test questions multi_hop (0–1 of 4 right; TF-IDF 4 of 4).
- Using TF-IDF in the router was decided after seeing these test scores **[post-hoc]**.

Source: session log 12 Dec (`scripts/train_query_classifier.py`); bge-small selection also in a session task output.

### EXP-008 Router versions and the XBRL facts lookup — 50 questions (48 with evidence), 12 Dec

| router (strict R@10 / MRR) | set 1 | set 2 | all 48 | lenient all 48 |
|---|---|---|---|---|
| frozen + rules (official) | 0.667 / 0.437 | 0.542 / 0.325 | 0.604 / 0.381 | 0.646 / 0.409 |
| fixed + rules **[post-hoc]** | 0.667 / 0.437 | 0.542 / 0.325 | 0.604 / 0.381 | 0.646 / 0.409 |
| fixed + TF-IDF classifier **[post-hoc]** | 0.667 / 0.480 | 0.583 / 0.343 | 0.625 / 0.411 | 0.667 / 0.439 |
| **fixed + TF-IDF + facts** **[post-hoc fixes; facts table not tuned]** | **0.750 / 0.492** | **0.708 / 0.483** | **0.729 / 0.487** | **0.750 / 0.512** |

EvR@10 / C@10 (strict, all 48): frozen 0.562 / 0.521; fixed + TF-IDF 0.573 / 0.521; + facts 0.646 / 0.562.

- The three post-hoc rule fixes (latest 10-K vs 10-Q, "which companies" keeping a named company, product names)
  route q26, q38, q41 correctly but change no score.
- Facts lookup used on 16 questions; q09, q10, q33, q34, q40, q42 now find their evidence. Lost rank: q03 (1 → 9),
  q22 (press-release evidence), q16, q43; mq02 loses its lenient piece.
- The system's router (`build_router(cfg, facts=True)`: frozen rules + TF-IDF + facts) gives the same scores,
  0.729 / 0.487 strict and 0.750 / 0.512 lenient (`eval/experiments_g.md`).

Source: session log 12 Dec; `docs/ai_usage_log.md` (facts row); saved in
`eval/results/retrieval_router_{frozen,fixed,fixed_tfidf,fixed_tfidf_facts}.txt`.

### Retrieval by question type (requirement B4) — strict, all 48 questions with evidence

| type | n | router frozen + rules (official design): R@10 / MRR / C@10 | system router (TF-IDF + facts): R@10 / MRR / C@10 |
|---|---|---|---|
| exact | 7 | 0.714 / 0.571 / 0.714 | 0.714 / 0.444 / 0.714 |
| semantic | 8 | 0.750 / 0.343 / 0.750 | 0.750 / 0.343 / 0.750 |
| temporal | 8 | 0.625 / 0.354 / 0.625 | **0.875 / 0.674 / 0.875** |
| relational | 7 | 0.857 / 0.857 / 0.714 | 0.857 / 0.786 / 0.714 |
| multi_hop | 9 | 0.222 / 0.167 / 0.111 | 0.556 / 0.368 / 0.222 |
| contradiction | 6 | 0.833 / 0.204 / 0.500 | 1.000 / 0.556 / 0.333 |
| unanswerable (with evidence) | 3 | 0.000 / 0.000 / 0.000 | 0.000 / 0.000 / 0.000 |
| **all** | 48 | 0.604 / 0.381 / 0.521 | 0.729 / 0.487 / 0.562 |

The facts lookup mainly helps temporal and multi_hop questions; exact questions lose MRR. Source:
`eval/results/retrieval_router_frozen.txt`, `eval/results/retrieval_router_fixed_tfidf_facts.txt` (the system router,
frozen rules + TF-IDF + facts, gives the same scores as the fixed version, EXP-008).

### EXP-009 Multi-step retrieval (rule-based decomposition) — ablation, 12 Dec

| strict R@10 / MRR (EvR@10 / C@10) | set 1 | set 2 | all 48 |
|---|---|---|---|
| router (fixed + TF-IDF + facts) | 0.750 / 0.492 (0.674 / 0.583) | 0.708 / 0.483 (0.618 / 0.542) | 0.729 / 0.487 (0.646 / 0.562) |
| router + multi-step | 0.750 / 0.491 (0.674 / 0.583) | 0.667 / 0.475 (0.576 / 0.500) | 0.708 / 0.483 (0.625 / 0.542) |

Lenient all 48: 0.750 / 0.512 → 0.729 / 0.508.

| C@10, all questions | n | strict router | strict multi-step | lenient router | lenient multi-step |
|---|---|---|---|---|---|
| multi_hop | 9 | 0.222 | 0.222 | 0.222 | 0.222 |
| relational | 7 | 0.714 | 0.714 | 0.714 | 0.714 |
| contradiction | 6 | 0.333 | 0.333 | 0.333 | 0.333 |

11 of 50 questions are split; 3 change, all worse (q32 loses its evidence through a false split on "than"; mq01, q43
drop 1–2 ranks). Source: session log 12 Dec; `docs/ai_usage_log.md`; `docs/failure_analysis.md` §5; saved in
`eval/results/retrieval_router_fixed_tfidf_facts.txt` and `eval/results/retrieval_multistep.txt`.

### Sensitivity: verified judgments only — all methods, 13 Dec

`python scripts/eval_retrieval.py --verified-only` uses only the 136 judgment rows marked `verified = yes`; the
official numbers above use all 225. A single value means no change.

| strict: R@10 / MRR, official → verified-only | set 1 (24) | set 2 (24) | all 48 |
|---|---|---|---|
| BM25, stop words kept | 0.333 / 0.206 | 0.375 / 0.286 → 0.375 / 0.171 | 0.354 / 0.246 → 0.354 / 0.189 |
| BM25, stop words removed | 0.375 / 0.245 | 0.375 / 0.281 → 0.333 / 0.188 | 0.375 / 0.263 → 0.354 / 0.216 |
| dense (bge-small) | 0.625 / 0.399 | 0.542 / 0.298 → 0.458 / 0.202 | 0.583 / 0.348 → 0.542 / 0.301 |
| RRF | 0.583 / 0.400 | 0.458 / 0.276 → 0.417 / 0.209 | 0.521 / 0.338 → 0.500 / 0.304 |
| router frozen (official) | 0.667 / 0.437 | 0.542 / 0.325 → 0.500 / 0.259 | 0.604 / 0.381 → 0.583 / 0.348 |
| router fixed | 0.667 / 0.437 | 0.542 / 0.325 → 0.500 / 0.259 | 0.604 / 0.381 → 0.583 / 0.348 |
| router fixed + TF-IDF | 0.667 / 0.480 | 0.583 / 0.343 → 0.500 / 0.263 | 0.625 / 0.411 → 0.583 / 0.371 |
| router fixed + TF-IDF + facts | 0.750 / 0.492 | 0.708 / 0.483 → 0.625 / 0.403 | 0.729 / 0.487 → 0.688 / 0.447 |
| router + multi-step | 0.750 / 0.491 | 0.667 / 0.475 → 0.583 / 0.398 | 0.708 / 0.483 → 0.667 / 0.445 |

| lenient: R@10 / MRR, official → verified-only | set 1 (24) | set 2 (24) | all 48 |
|---|---|---|---|
| BM25, stop words kept | 0.375 / 0.275 | 0.375 / 0.286 | 0.375 / 0.281 |
| BM25, stop words removed | 0.417 / 0.287 | 0.375 / 0.281 | 0.396 / 0.284 |
| dense (bge-small) | 0.667 / 0.440 | 0.542 / 0.298 → 0.500 / 0.272 | 0.604 / 0.369 → 0.583 / 0.356 |
| RRF | 0.667 / 0.440 | 0.458 / 0.276 → 0.458 / 0.275 | 0.562 / 0.358 |
| router frozen (official) | 0.750 / 0.493 | 0.542 / 0.325 | 0.646 / 0.409 |
| router fixed | 0.750 / 0.493 | 0.542 / 0.325 | 0.646 / 0.409 |
| router fixed + TF-IDF | 0.750 / 0.536 | 0.583 / 0.343 → 0.542 / 0.336 | 0.667 / 0.439 → 0.646 / 0.436 |
| router fixed + TF-IDF + facts | 0.792 / 0.542 | 0.708 / 0.483 → 0.667 / 0.476 | 0.750 / 0.512 → 0.729 / 0.509 |
| router + multi-step | 0.792 / 0.541 | 0.667 / 0.475 → 0.625 / 0.468 | 0.729 / 0.508 → 0.708 / 0.504 |

Set-2 retrieval scores use 112 relevance judgments, of which 72 were AI-drafted and not hand-verified (89 of all
225). The true set-2 score lies between the verified-only figure (lower bound) and the official one (upper bound);
e.g. frozen router, strict Recall@10: 0.500–0.542. The ranking of the methods is similar under both. (All 72
unverified set-2 rows are "yes" judgments, so dropping them can only lower a score. Set 1 is unchanged.)
Source: `eval/results/retrieval_verified_only.txt` (official run repeated alongside; identical to the saved files).

### Retrieval experiments of requirement G (chunk size, embedding model, exact vs HNSW)

See §11.

---

## 4. Near-duplicate detection (MinHash + LSH, from scratch) — 12 Dec

| what | result |
|---|---|
| Near-duplicate document pairs (containment ≥ 0.8) | 9: each 10-K with its annual-report PDF (AAPL, AMD, INTC, NVDA), AMD 10-K vs 10-K/A, consecutive 10-Qs (MSFT, AMD) |
| Near-duplicate chunk pairs across documents (Jaccard ≥ 0.8) | 1,021 |
| Known case: Apple 10-K HTML vs annual-report PDF | detected: containment estimate 0.85 (exact 0.82); Jaccard only 0.52 |
| Planted duplicates (50 chunks, 5% of words changed) | recall at 0.8: 0/50; LSH candidate recall 49/50; exact Jaccard 0.59–0.70 (predicted 0.63) |
| Estimate vs exact Jaccard (200 candidate pairs) | mean error 0.033, max 0.138, 196/200 within ± 0.1, bias +0.006 |
| Run time | full run 66 s; re-run with nothing new 2.3 s |
| Borderline pair | MSFT 10-Q Dec 2025 vs Mar 2026: estimate 0.82, exact 0.79 |

Settings: 5-word shingles, 128 hashes, 32 bands × 4 rows, seed 42. Exact duplicates: SHA-256 at insert time (ADR-004).
Source: session log 12 Dec (`scripts/eval_dedup.py`); near_duplicates table.

## 5. Document classifier (TF-IDF + logistic regression on chunks, majority vote) — leave-one-company-out, 12 Dec

| held-out company | documents | document accuracy | chunk accuracy |
|---|---|---|---|
| AAPL | 11 | 0.818 | 0.370 |
| AMD | 12 | 0.500 | 0.519 |
| INTC | 11 | 0.818 | 0.533 |
| MSFT | 12 | 0.583 | 0.429 |
| NVDA | 11 | 1.000 | 0.532 |
| **all** | **57** | **0.737** (42/57) | **0.490** |

| true \ predicted | 10-K | 10-Q | press release | annual report | other |
|---|---|---|---|---|---|
| 10-K | 8 | 1 | 0 | 2 | 0 |
| 10-Q | 7 | 13 | 0 | 0 | 0 |
| press release | 0 | 0 | 19 | 1 | 0 |
| annual report | 2 | 0 | 0 | 2 | 0 |
| other | 2 | 0 | 0 | 0 | 0 |

Source: session log 12 Dec (`scripts/train_doc_classifier.py`); `docs/ai_usage_log.md`.

## 6. Relation extraction — 40 random relations (seed 42), labelled by the author, 12 Dec

| relation | correct | n | precision |
|---|---|---|---|
| reports | 6 | 35 | 0.171 |
| acquires | 1 | 3 | 0.333 |
| partners_with | 0 | 2 | 0.000 |
| **all** | **7** | **40** | **0.175** |

Source: `eval/relations_sample.csv`; `docs/ai_usage_log.md`; `docs/failure_analysis.md` §4. NER itself was not evaluated.

## 7. Contradiction detection

Labels: entity, period, scope, terminology, rounding, recast, genuine, none. v1 = rules (entity → period → scope →
rounding/recast) then NLI (`cross-encoder/nli-deberta-v3-small`); v2 adds a terminology step after scope **[post-hoc:
built after the v1 errors on the pairs were seen]**. Official: v1 (`contradiction_version: v1`).

**Development history (all on unverified draft labels)**

| pairs | full module | NLI alone | cosine baseline (bge-small ≥ 0.9) | note |
|---|---|---|---|---|
| 39 (31 real + 8 synthetic) | 0.872 (real 0.839, synthetic 1.000) | 0.282 (0.097 / 1.000) | 0.154 (0.032 / 0.625) | before the scope label |
| 44 (36 real + 8 synthetic) | 0.955 (0.944 / 1.000) | 0.250 (0.083 / 1.000) | 0.136 (0.028 / 0.625) | scope label + 5 scope pairs; 3 pairs relabelled terminology → scope |

**46 pairs (38 real + 8 synthetic), original labels (c26 = terminology)**

| method | all | real | synthetic | genuine-or-not accuracy |
|---|---|---|---|---|
| v1 | 0.913 | 0.895 | 1.000 | 0.978 |
| v2, first version (name trigger also within rounding) | 0.848 | 0.816 | 1.000 | 0.978 |
| v2 | 0.935 | 0.921 | 1.000 | 0.978 |
| NLI alone | 0.239 | 0.079 | 1.000 | 0.565 |
| cosine baseline | 0.130 | 0.026 | 0.625 | 0.848 |

**46 pairs, corrected labels (c26 → none, after the terminology definition was narrowed) [post-hoc label correction]**

| method | all | real | synthetic | genuine precision | genuine recall |
|---|---|---|---|---|---|
| **v1 (official)** | **0.935** | 0.921 | 1.000 | 0.900 | 1.000 |
| v2 | 0.957 | 0.947 | 1.000 | 0.900 | 1.000 |
| NLI alone | 0.261 | 0.105 | 1.000 | 0.310 | 1.000 |
| cosine baseline | 0.152 | 0.053 | 0.625 | 0.600 | 0.667 |

Remaining errors: c33 (recast → genuine in v1 and v2; "609" not read as an amount), c45 (terminology → recast in both;
first-column limitation), c46 (terminology → none in v1 only). Layer 1 on the facts table: 310 terminology, 18
rounding, 15 recast, 2 genuine pairs (recast/genuine all from NVIDIA's 2024 stock split).

These results were computed with c45 and c46 as real, then unverified pairs. Re-run on 13 Dec after all 38 real pairs
were verified (c35, c36, c45, c46 ticked; no label changed; c45, c46 `synthetic` set back to `no`): identical numbers
(`scripts/eval_contradiction.py`).
Sources: `docs/ai_usage_log.md` (contradiction rows and corrections); session logs 12 Dec; `scripts/eval_contradiction.py`;
`eval/contradiction_pairs_draft.csv`.

---

## 8. Verifier evaluation (requirement F)

60 claims: 30 real claims from the frozen run `eval/answers/qwen3_4b/` (stratified by verifier verdict: 10 supported,
10 uncertain, 10 rejected; seed 42; ≤ 2 per question; labelled by the author) and 30 planted errors (10 number × 1.15,
10 company swap, 10 year ± 1; gold = unsupported). Positive class = unsupported. Official rule, fixed before the results:
"uncertain" counts as flagged.

**Methods** (P / R / F1 / accuracy)

| method | all (60) | real (30) | synthetic (30) |
|---|---|---|---|
| **verifier (official)** | 0.72 / 0.79 / 0.76 / 0.67 | 0.40 / 0.89 / 0.55 / 0.57 | 1.00 / 0.77 / 0.87 / 0.77 |
| NLI entailment < 0.5 alone | 0.69 / 0.90 / 0.78 / 0.67 | 0.33 / 0.89 / 0.48 / 0.43 | 1.00 / 0.90 / 0.95 / 0.90 |
| LLM self-check (qwen3:4b) | 1.00 / 0.15 / 0.27 / 0.45 | – / 0.00 / 0.00 / 0.70 | 1.00 / 0.20 / 0.33 / 0.20 |
| citation present | – / 0.00 / 0.00 / 0.35 | – / 0.00 / 0.00 / 0.70 | – / 0.00 / 0.00 / 0.00 |

Verifier confusion (all 60): TP 31, FP 12, FN 8, TN 9.

Time per claim (mean over the 60 claims): verifier 0.0517 s, NLI alone 0.0473 s, LLM self-check 2.8062 s,
citation 0.0000 s. Source: session log (`scripts/eval_verifier.py methods`, line "Seconds per claim").

**Real claims by stratum** (gold labels: supported stratum 9 supported / 1 unsupported; uncertain 8 / 2; rejected 4 / 6)

| stratum (n = 10 each) | verifier P / R / F1 / acc | NLI alone | LLM | citation |
|---|---|---|---|---|
| supported | – / 0.00 / 0.00 / 0.90 | 0.00 / 0.00 / 0.00 / 0.40 | – / 0.00 / 0.00 / 0.90 | – / 0.00 / 0.00 / 0.90 |
| uncertain | 0.20 / 1.00 / 0.33 / 0.20 | 0.20 / 1.00 / 0.33 / 0.20 | – / 0.00 / 0.00 / 0.80 | – / 0.00 / 0.00 / 0.80 |
| rejected | 0.60 / 1.00 / 0.75 / 0.60 | 0.67 / 1.00 / 0.80 / 0.70 | – / 0.00 / 0.00 / 0.40 | – / 0.00 / 0.00 / 0.40 |

**Planted errors by mutation** (all gold unsupported, so accuracy = recall)

| mutation (n = 10 each) | verifier | NLI alone | LLM | citation |
|---|---|---|---|---|
| number × 1.15 | 0.60 | 1.00 | 0.10 | 0.00 |
| company swap | 1.00 | 0.90 | 0.30 | 0.00 |
| year ± 1 | 0.70 | 0.80 | 0.20 | 0.00 |

*Stratum and mutation tables computed from `eval/verifier_methods.csv` (13 Dec); they reproduce the headline numbers.*
The real-claim numbers come from a stratified sample and do not reflect how often each verdict occurs in practice.

**Sensitivity to the uncertain rule** (secondary analysis **[post-hoc]**)

| subset | rule | P | R | F1 | accuracy |
|---|---|---|---|---|---|
| all (60) | uncertain = flagged (official) | 0.72 | 0.79 | 0.76 | 0.67 |
| all (60) | uncertain = supported | 0.88 | 0.74 | 0.81 | 0.77 |
| real (30) | official | 0.40 | 0.89 | 0.55 | 0.57 |
| real (30) | uncertain = supported | 0.60 | 0.67 | 0.63 | 0.77 |
| synthetic (30) | both rules | 1.00 | 0.77 | 0.87 | 0.77 |

Errors (official rule): 8 false negatives (R26 + S05, S06, S07, S23, S26, S27, S30; all passed with "numbers found in
the cited evidence"), 12 false positives (8 uncertain, 4 rejected). 21 of the 60 claims cite more than the 48 lines NLI
reads (*computed from the stored evidence*, `docs/failure_analysis.md` §2).
Sources: `eval/verifier_methods.csv`, `eval/verifier_claims.csv`, `eval/verifier_errors.md`, `docs/failure_analysis.md`.

**Development of the verifier (3 development questions, not evaluation questions)**

| version | Q1 Apple FY2025 net sales | Q2 NVIDIA vs AMD data center | Q3 Apple FY2030 forecast |
|---|---|---|---|
| first (max contradiction over all cited lines) | correct claim rejected (contradiction 0.83), abstain after retry, 16.2 s | AMD claim wrongly rejected (0.84), partial | abstain |
| final (contradiction only on lines with the claim's numbers) | accept, 5.3–7.1 s | partial: NVIDIA "Q3 2026" rejected by the period check, 7.1–8.1 s | abstain, 3.0–3.1 s |

Source: `docs/ai_usage_log.md` (verifier row).

## 9. Answer-level results of the generator + verifier

### First (frozen, unseeded) run `eval/answers/qwen3_4b/`, 12 Dec

accept 19 / partial 18 / abstain 13; retry rounds 13; claims 63 supported, 23 uncertain, 13 rejected (rejection
reasons: 7 NLI contradiction, 6 period, 1 company, 1 number); 0 invalid JSON, 0 Ollama failures; latency median 7.97 s,
p90 12.78 s; correct abstention 4/5 (q25 answered), false abstention 9/45. Source: session log 12 Dec.

### Official run `eval/answers/qwen3_4b_seed42_run1/` (seed 42, Ollama 0.40.21)

| | value |
|---|---|
| accept / partial / abstain | 16 / 19 / 15 |
| retry rounds | 16 (final: 10 abstain, 4 partial, 2 accept; coverage gap closed for mq02, q03, q22, q33) |
| supported claims (rejected / uncertain) | 61 (16 / 24) |
| correct abstention (unanswerable) | **5/5** |
| false abstention (answerable) | **10/45** (22%): mq01, q26, q28, q32, q35, q37, q38, q39, q41, q47; relational 3/7, exact 2/7, multi_hop 2/9, contradiction 1/6, semantic 1/8, temporal 1/8 |
| latency median / p90 | 8.7 / 12.8 s (generation median 6.1 s) |
| prompt tokens median; output tokens/s median | 4,406; 78.4 |

Sources: `eval/README.md`; `eval/experiments_g.md` (baseline row); `eval/answer_report.md`.

### Basic RAG baseline run `eval/answers/basic_rag_seed42/` (dense top 8, same generator and prompt, no router, no facts lookup, no verifier, no retry), 12 Dec

| | value |
|---|---|
| abstained | 5 of 50: 3 of 5 unanswerable (correct), 2 of 45 answerable (wrong) |
| claims (no verification, all kept) | 91 |
| latency median / p90 | 5.9 / 7.9 s (generation median 5.8 s) |
| prompt tokens median | 3,831 |

*Computed from `eval/answers/basic_rag_seed42/*.json` (14 Dec).* Answer quality: §10.

### Retry ablation (seeded run1 vs seeded `--no-retry`), 12 Dec

| | no retry | retry (run1) |
|---|---|---|
| accept / partial / abstain | 14 / 19 / 17 | 16 / 19 / 15 |
| correct abstention | 5/5 | 5/5 |
| false abstention | 12/45 | 10/45 |
| supported claims | 61 | 61 |

The 34 questions that never retried are identical in both runs. On the 16 retried questions: helped 4 (q03, q33
abstain → accept; mq02, q22 abstain → partial), hurt 2 (mq01, q41 partial → abstain), unchanged 10. mq02's partial
answer is wrong by the human labels. The earlier unseeded comparison (no retry 14/19/17 vs frozen run 19/18/13) is
**superseded**: 11 of its 37 never-retried questions differed through run-to-run noise.
Sources: session log 12 Dec (`scripts/eval_verifier.py noretry`); `eval/README.md`; `docs/failure_analysis.md` §7.

### Reproducibility

| comparison | result |
|---|---|
| Unseeded, temperature 0: `qwen3_4b_noretry` vs frozen run, the 37 never-retried questions | 11 differ with identical evidence (q07, q08, q21, q22, q25, q27, q29, q30, q31, q33, q42) |
| Seed 42, Ollama 0.40.21: run1 vs run2 | **identical on 50/50** (answer text, claims, citations, decision) |
| Frozen unseeded run vs seeded run1 | different model answer on 30/50, different outcome on 16/50 |
| Seed 42, Ollama **0.40.22** (auto-update 12 Dec 23:33): reruns vs run1 | matched run1 on **22/50**; the two reruns also differ from each other (16 vs 14 abstentions); identical prompts (q01: 3,167 prompt tokens in both) |
| App (Streamlit) vs run1, q02, Ollama 0.40.21 | identical answer and token counts |
| Dependency-test controls vs run1 (Ollama 0.40.22) | 4 of 18 differ (q04, q16, q21, q33) |

Generation is reproducible only on the same Ollama version: model `qwen3:4b` (id 359d7dd4bcda), Ollama 0.40.21 for the
official run. Sources: `eval/README.md`; `eval/experiments_g.md`; `docs/failure_analysis.md` §6; `eval/dependency_test.md`.

## 10. Answer quality

### Human labels (author) on the official run

| type | n | correct / partial / incorrect | accuracy | accuracy when answered | coverage |
|---|---|---|---|---|---|
| exact | 7 | 3 / 0 / 2 | 0.43 | 0.60 | 5/7 |
| semantic | 8 | 3 / 0 / 4 | 0.38 | 0.43 | 7/8 |
| temporal | 8 | 6 / 0 / 1 | 0.75 | 0.86 | 7/8 |
| relational | 7 | 1 / 3 / 0 | 0.36 | 0.62 | 4/7 |
| multi_hop | 9 | 0 / 0 / 7 | 0.00 | 0.00 | 7/9 |
| contradiction | 6 | 2 / 2 / 1 | 0.50 | 0.60 | 5/6 |
| unanswerable (abstained correctly) | 5 | – | 1.00 | – | – |
| **answerable, all** | 45 | 15 / 5 / 15 | **0.39** | **0.50** | **35/45** |

Abstention: 15 abstentions = 5 correct + 10 wrong; 0 "should have abstained". Incorrect answers by cause: wrong
period 5, other/incomplete 5, wrong company or metric 3, stale number 2. Of the 10 wrong abstentions, 9 come from the
verifier (no supported claim) and 1 (q38) from the model *(computed from the run1 JSON files, `docs/failure_analysis.md` §1)*.
Source: `eval/answer_report.md`, `eval/answer_human.csv`.

### Automatic key-number score (share of the gold answer's key numbers found, within 0.5%)

28 answerable questions have numbers in the gold answer; unanswerable questions score 1 if the variant abstained.

| type | scored / n | official final (verified) | official draft (no verifier) | basic RAG (dense top 8, same generator) |
|---|---|---|---|---|
| exact | 2 / 7 | 0.50 | 0.62 | 0.62 |
| semantic | 2 / 8 | 0.50 | 0.50 | 0.00 |
| temporal | 8 / 8 | 0.56 | 0.42 | 0.31 |
| relational | 2 / 7 | 0.75 | 0.75 | 0.62 |
| multi_hop | 8 / 9 | 0.30 | 0.32 | 0.18 |
| contradiction | 6 / 6 | 0.45 | 0.63 | 0.52 |
| unanswerable (abstained) | 5 / 5 | **1.00** | 0.60 | 0.60 |
| **answerable, all** | 28 / 45 | **0.47** | **0.48** | **0.34** |

| answered questions only: score (answered / scored) | final | draft | basic RAG |
|---|---|---|---|
| answerable, all | 0.55 (24/28) | 0.48 (28/28) | 0.35 (27/28) |
| contradiction | 0.54 (5/6) | 0.63 (6/6) | 0.52 (6/6) |
| multi_hop | 0.40 (6/8) | 0.32 (8/8) | 0.20 (7/8) |
| temporal | 0.64 (7/8) | 0.42 (8/8) | 0.31 (8/8) |

All key numbers found: final 8/28, draft 7/28, basic 6/28. Abstained on answerable questions: final 10/45, draft 1/45,
basic 2/45. (The 0.468 of §11 is the same final score before rounding.)
Sources: `eval/answer_auto.csv`; session log 12 Dec (`scripts/eval_answers.py auto`); basic RAG answers in
`eval/answers/basic_rag_seed42/`.

### Agreement: automatic score vs human labels (33 questions with both)

Exact agreement **24/33**; mean automatic 0.55 vs human 0.53.

| automatic \ human | 1 | 0.5 | 0 |
|---|---|---|---|
| correct | 12 | 1 | 0 |
| partial | 4 | 2 | 4 |
| incorrect | 0 | 0 | 10 |

Source: `eval/answer_report.md`.

### Evidence-dependency test (requirement D) — leave-one-document-out on run1's saved evidence, Ollama 0.40.22, 13 Dec

| | automatic criterion (fixed before the run; official) | content reading (AI-assisted analysis, not independently checked by the author) |
|---|---|---|
| depends on the combination | **5/18**: q06, q14, q16, q27, q40 | **6/18**: q14, q16, q22, q40, q43, q45 |
| one document suffices | 13 | 11 |
| not demonstrable (control noise) | 0 | 1 (q21) |
| control differs from run1 | 4 (q04, q16, q21, q33) | |

18 of 50 questions cite ≥ 2 documents; 68 generate + verify runs in 7.4 min (median 7.3 s per control, 5.9 s per
removal; generation 98% of the time). Source: `eval/dependency_test.md`, `eval/dependency/`.

## 11. Requirement G: optimisation experiments (12–13 Dec, seed 42)

Hardware: RTX 5050 Laptop GPU 8 GiB, Ryzen 9 8940HX, 15.2 GiB RAM; Python 3.11.9, torch 2.11.0+cu128,
sentence-transformers 6.3.0, faiss-cpu 1.16.1. Retrieval: 48 questions with evidence, router = `build_router(cfg, facts=True)`.

**Chunk size** (lenient; each setting re-chunked and re-indexed on a copy)

| chunk / overlap | chunks | over 512 tokens | re-chunk | BM25 build | dense encode | BM25 R@10 / MRR | dense | router |
|---|---|---|---|---|---|---|---|---|
| 150 / 30 | 12,948 | 0.1% | 375 s | 0.8 s | 42.4 s | 0.375 / 0.221 | 0.479 / 0.304 | 0.667 / 0.397 |
| **250 / 50 (control)** | 7,772 | 0.7% | 394 s | 0.7 s | 44.7 s | 0.396 / 0.284 | 0.625 / 0.373 | 0.771 / 0.516 |
| 400 / 80 | 4,866 | 54.6% | 377 s | 0.7 s | 30.6 s | 0.521 / 0.342 | 0.542 / 0.355 | 0.792 / 0.526 |

**Embedding model** (stored 250/50 chunks)

| model | dim | encode (GPU) | index | chunks over limit | dense R@10 / MRR strict | lenient | router strict | router lenient |
|---|---|---|---|---|---|---|---|---|
| **bge-small-en-v1.5** | 384 | 44.2 s | 11.4 MB | 0.7% (512) | 0.583 / 0.348 | 0.604 / 0.369 | 0.729 / 0.487 | 0.750 / 0.512 |
| bge-base-en-v1.5 | 768 | 116.7 s | 22.8 MB | 0.7% (512) | 0.625 / 0.373 | 0.625 / 0.392 | 0.729 / 0.477 | 0.729 / 0.491 |
| all-MiniLM-L6-v2 | 384 | 10.6 s | 11.4 MB | 99.6% (256) | 0.438 / 0.155 | 0.458 / 0.164 | 0.646 / 0.414 | 0.688 / 0.430 |

Dense search per question (encoding + scan): 9.9 / 14.0 / 9.6 ms; router 16–19 ms.

**Exact vs approximate (HNSW, faiss)**: exact numpy scan 0.139 ms per question; HNSW M=16 efSearch 64: 0.059 ms,
top-10 overlap 0.994, same R@10 / MRR as exact; efSearch 10: 0.023 ms, overlap 0.842, dense strict R@10 0.500 (−4
questions). Router scores unchanged in every HNSW setting (it requests 100 candidates).

**Generation** (50 questions; key-number score on 28; Ollama 0.40.22 except run1)

| run | score | correct abst. (5) | false abst. (45) | accept / partial / abstain | supported (rejected / uncertain) | latency median / p90 | prompt tokens | out tok/s | failures | GPU memory |
|---|---|---|---|---|---|---|---|---|---|---|
| baseline run1 (0.40.21, official) | 0.468 | 5 | 10 | 16 / 19 / 15 | 61 (16 / 24) | 8.7 / 12.8 s | 4,406 | 78.4 | 0 | 3.9 GB model |
| baseline rerun | 0.438 | 5 | 11 | 18 / 16 / 16 | 58 (17 / 24) | 7.7 / 13.0 s | 4,342 | 79.7 | 0 | 5,151 MiB peak |
| baseline rerun 2 | 0.451 | 5 | 9 | 18 / 18 / 14 | 60 (15 / 23) | 7.9 / 12.1 s | 4,342 | 79.3 | 0 | 5,407 MiB |
| *noise band* | *0.438–0.468* | *5* | *9–11* | | | | | | | |
| k = 4 | 0.355 | 4 | 12 | 18 / 16 / 16 | 58 (11 / 22) | 5.6 / 12.1 s | 2,334 | 86.8 | 0 | 5,127 MiB |
| k = 12 | 0.268 | 5 | 15 | 15 / 15 / 20 | 43 (33 / 20) | 8.6 / 23.8 s | 5,459 | 76.2 | 1 | 5,213 MiB |
| num_ctx 4096 | 0.098 | 5 | 31 | 6 / 8 / 36 | 21 (96 / 12) | 17.2 / 244.2 s | 2,050 | 84.2 | 5 | 4,547 MiB |
| qwen3:1.7b | 0.382 | 4 | 9 | 13 / 24 / 13 | 66 (32 / 26) | 5.4 / 10.6 s | 4,563 | 148.6 | 0 | 3,737 MiB |
| qwen3:8b | 0.396 | 5 | 13 | 19 / 13 / 18 | 53 (33 / 24) | 8.0 / 17.3 s | 4,311 | 54.5 | 0 | 7,527 MiB |

num_ctx 4096: 27/50 prompts exceed 4,096 tokens; 25 were silently truncated to 2,050 tokens; the truncation warning
fired twice. qwen3:8b per question **[post-hoc analysis]**: 4 questions score lower than 4B (q03, q11, q14, q45); of the
three with 4B = 1.0 in all runs, one is a real 8B error (q45). Source: `eval/experiments_g.md`, `eval/experiments_g/`,
`docs/failure_analysis.md` §6–7.

## 12. Runtime and latency

| step | time | source |
|---|---|---|
| BM25 build (7,715 chunks) / load / per question | 1.0–1.1 s / 0.3–1.3 s / 3–10 ms | session log 11 Dec |
| Dense encode, GPU / CPU | 78.0 s / 528.1 s (later, same GPU: 44.2 s) | session log 11 Dec; `eval/experiments_g.md` |
| Dense per question (loaded index) | 11 ms GPU, 17 ms CPU (≈ 100–134 ms right after a full rebuild, cause not found) | session log 11 Dec |
| Router per question | 16–19 ms | `eval/experiments_g.md` |
| MinHash full run / incremental | 66 s / 2.3 s | session log 12 Dec |
| NER + relations, 57 documents | about 6 min | `docs/ai_usage_log.md` |
| Re-chunk (incl. extraction and MinHash) | 375–394 s | `eval/experiments_g.md` |
| Query classifier training | TF-IDF 0.02 s; DistilBERT 13 s; bge-small 8 s (GPU) | session log 12 Dec |
| Answer, official run | median 8.7 s, p90 12.8 s (generation median 6.1 s) | `eval/experiments_g.md` |
| Verifier per answer, official run | median 0.12 s (`verifier_s`; 50 answers, 4 of them 0 s with no claim to check; median of the other 46: 0.14 s) | *computed from `eval/answers/qwen3_4b_seed42_run1/*.json`* |
| Verifier methods per claim (60 claims) | verifier 0.0517 s, NLI alone 0.0473 s, LLM self-check 2.8062 s, citation 0.0000 s | session log (`scripts/eval_verifier.py methods`) |
| One-off load of indexes and models (scripts) | about 17 s | session log 12 Dec |

## 13. App (Streamlit): memory and upload timings — isolated database copy, 12 Dec

| step | duration | server private memory | free RAM |
|---|---|---|---|
| before the test | – | – | 5.31 GB |
| server listening | 1.8 s | 54 MB | 4.65 GB |
| page loaded (models and indexes) | 18.4 s | 3,848 MB | 3.22 GB |
| 1 Ask (incl. model reload to num_ctx 8192) | 42.2 s | 5,168 MB | 2.58 GB |
| 2 Compare retrieval | 5.8 s | 5,169 MB | 2.43 GB |
| 3 Documents tab | 2.6 s | 5,169 MB | 2.40 GB |
| 4 Upload a fictional HTML report | 16.4 s (index updated in 0.03 s) | 5,283 MB | 2.16 GB |
| 5 Search the uploaded word | 3.7 s | 5,282 MB | 2.26 GB |
| 6 Remove uploaded | 5.3 s (1 document, 1 chunk removed in 0.19 s) | 5,281 MB | 2.25 GB |
| 7 Search again | 3.5 s (0 results) | 5,281 MB | 2.24 GB |

Warm-up button (after the fix that sends num_ctx/temperature/seed): model loaded in 5.9 s at context 8192 (3.9 GB in
`ollama ps`). Streamlit `AppTest` with Ollama: startup 14–20 s; q02 6.7 s (partial), Microsoft vs Apple revenue 8.1 s
(accept). Source: session logs 12 Dec; commit 4085e0d.

**Later app checks (13 Dec, isolated database copy, real Ollama)**

| check | result |
|---|---|
| after the code-audit fixes (commit 5e439cf) | live AppTest 15/15: invalid upload period rejected; upload searchable and removed; uploaded XBRL fact found and removed; impossible date ("February 30") no crash; real database unchanged (62 documents, 0 uploaded) |
| retrieval and contradiction outputs after the audit fixes | identical to the saved results (apart from timings) |
| after the visual polish (commit d35d7fc) | browser test: warm-up 2.5 s; Ask "Microsoft vs Apple revenue fiscal 2026" accept in 11.1 s; Compare: all 5 methods; upload of a fictional file: index updated in 0.17 s, found by BM25, removed, then 0 hits |
| unit tests | 120 pass (offline with an empty model cache: model tests skip) |

Source: session logs 13 Dec; `docs/decisions.md` D38.

---

## Open issues found while compiling this file

- `eval/contradiction_pairs_draft.csv`: c45 and c46 had `synthetic = yes` from commit 2150e4c to 13 Dec, although they
  are real pairs; fixed (`synthetic = no`). `scripts/apply_contradiction_review.py` does not write that column
  (replaying it on the state before 2150e4c leaves `synthetic = no`), so the change came from a hand edit of the CSV.
- Microsoft's 8-K segment-recast PDF (accession 0001193125-26-436149) is stored with the form type "annual report
  PDF", the type given to all PDFs, so answers and the dependency test cite it as "MSFT annual report PDF 2026-06-30"
  (e.g. q04). Its accession and content are correct; only the label is wrong. Not changed, because it would alter the
  evaluated store.
- `docs/decisions.md` D18 said "74 'no' judgments not verified"; the correct count is 89 unverified judgments: set 1 2
  "yes" + 15 "no", set 2 72 "yes" (§2).
- Output tokens/s median of the official run is 78.3 when computed from the answer files and 78.4 in
  `eval/experiments_g.md` (different averaging); immaterial.