# AI Usage Declaration

Generative AI was used during development, as permitted and encouraged by the examination brief.
This log records which components were AI-generated or AI-assisted, a summary of the significant
prompts (task descriptions, not transcripts), what I changed, and how I verified the result.
I am responsible for the correctness, reproducibility and originality of everything submitted.

## Tools

| Tool | Used for |
|---|---|
| Claude (Anthropic, Claude Opus 5.5), chat | Requirements analysis, design advice, explanations of methods, code review, analysis of experiment results; Day-1 code (10 Dec, before I switched to Claude Code) |
| Claude Code (Anthropic) | All code from 10 Dec 12:18 onwards, written from my task descriptions |
| Claude, separate sessions | Feasibility check of the filings, diagnosis of ingestion weak spots, drafting evaluation questions and relevance judgments |

## Log

| Date | Component | Prompt summary (task given to the AI) | AI contribution | My changes / decisions | Verification |
|---|---|---|---|---|---|
| 2026-12-10 | Corpus feasibility check (Microsoft, Apple) | Find period, scope and terminology differences between 10-K, 10-Q and 8-K filings; draft cross-document questions | Examples with filing references; 5 draft questions | Kept all five companies (the report suggested starting with two); used questions Q1–Q4 as mq01–mq04 and dropped Q5 (duplicate of q21); accepted rewording the Q3 answer to reflect rounding ("fell slightly; both figures rounded"); applied the suggestion to raise the download to 4 10-Qs per company to include Microsoft's pre-recast figures | Microsoft figures re-checked against EDGAR in a second AI fetch; arithmetic re-computed. Apple figures not yet checked by me |
| 2026-12-10 | `acquisition/edgar_client.py`, `scripts/download_corpus.py` | Write an EDGAR downloader that respects SEC fair access and writes a provenance manifest | Generated code | Raised 10-Qs per company from 2 to 4 | Unit tests; live download on my laptop: 50 HTML filings + 5 XBRL files |
| 2026-12-10 | `ingestion/loaders.py`, `chunker.py`, `pipeline.py`, `store/metadata_store.py`, `scripts/ingest_corpus.py`, `scripts/inspect_store.py` | Write loaders for HTML, PDF and XBRL JSON, a chunker with citation offsets, and a SQLite store with exact-duplicate detection and incremental ingestion | Generated code | — | 12 unit tests passing; `inspect_store.py` on the real corpus (55 documents, 5,833 chunks, 139,104 facts) |
| 2026-12-10 | PDF sources | Find annual-report PDFs of the five companies for the covered period | List of URLs | Downloaded the 6 PDFs myself | Each file opened; sources recorded in `docs/provenance.md` |
| 2026-12-10 | PDF fake-bold fix (`loaders.py`), `scripts/reingest_pdfs.py` | Fix doubled letters ("rreevveennuuee") in the Intel PDF | Fix v1, then v2 after v1 failed on the real file | Ran the re-ingest | v1 incomplete (see Corrections); v2 tested on Intel pages 25–32: 0 doubled words; real "ll" kept |
| 2026-12-10 | `tests/`, `docs/adr/ADR-001`, `ADR-004`, `docs/provenance.md`, `eval/README.md` | Write unit tests and document the domain, preprocessing and evaluation decisions | Generated drafts | — | Read and checked against the code and sources |
| 2026-12-11 | Ingestion diagnosis | Measure weak spots of the ingested text (missing headings, glued bullets, restatement candidates, PDF text) | Measured findings | Chose which issues to fix and which to document as limitations | Numbers reproduced from the database |
| 2026-12-11 | PDF word spacing (ADR-008), glued bullets, PDF header/footer removal, tests | Fix missing word spaces in the Microsoft PDF; separate bullets; remove running headers/footers | Generated code + ADR-008 with measured comparison of 7 settings | — | Glued words in the MSFT PDF: 65.2 → 0.1 per 1,000 tokens; tests pass |
| 2026-12-11 | Evaluation questions (`eval/queries.csv`, 25 questions) | Draft test questions of seven types with gold answers and evidence quotes | **All 25 questions drafted by AI** (21 in a separate session, 4 multi-step questions from the feasibility check) | _fill in: which questions/answers I edited_ | Every evidence quote found in the corpus (automatic check). My check of the gold answers: _fill in — see `verified_by`_ |
| 2026-12-11 | `retrieval/bm25.py`, `tests/test_bm25.py` | Implement BM25 from scratch (standard library only), with a tokenizer, incremental indexing and saving | Generated code; worked 3-chunk example with expected values | — | Tests: worked example (scores 0.5192 / 1.6293), same ranking as the `rank_bm25` library, incremental = full build |
| 2026-12-11 | `scripts/eval_retrieval.py` | Evaluate retrieval: Recall@10, MRR, evidence recall, Complete@10, per question type, strict and lenient | Generated code | Decided to report strict and lenient | Output read question by question |
| 2026-12-11 | Query stop-word removal | Add an option to drop standard English stop words from queries; evaluate both settings | Generated code | Chose a standard stop-word list (not tuned on test questions); turned it on | Measured: Recall@10 (strict) 0.292 → 0.375 |
| 2026-12-11 | `retrieval/dense.py`, `tests/test_dense.py` | Dense retrieval with bge-small-en-v1.5, query prefix, saved embeddings, GPU/CPU | Generated code | Chose bge-small over MiniLM because of the 512-token limit | Tests pass; identical rankings on GPU and CPU; encode time 78 s (GPU) vs 528 s (CPU) |
| 2026-12-11 | `retrieval/fusion.py`, `retrieval/router.py` | Reciprocal Rank Fusion (k=60) and a rule-based router with company and date filters | Generated code; worked RRF example for the test | — | Tests (X > Z > Y example); evaluation: router best (Recall@10 strict 0.667, lenient 0.750) |
| 2026-12-11 | `scripts/pool_judgments.py`, `eval/pooled_judgments.csv` | Pool the top 5 chunks of every method for 8 questions; judge relevance | Script; **draft yes/no judgments for all 113 chunks** | Verified judgments; changed q08 chunk 33634 from yes to no | Verified by me: 35 of 38 "yes", 47 of 75 "no" (63%); marked per row in the `verified` column |
| 2026-12-12 | Training questions for the question-type classifier (`train/query_types.csv`, 420 questions) | Write about 60 questions per type from randomly sampled corpus passages; remove questions too close to an evaluation question | **All 420 questions and their type labels written by AI**; sampling and leak-check scripts | Removed tr311 and tr333 after review (replaced by tr450, tr451) | 70 labels checked by Utkarsh Gaigole, agreement 92.9% (Cohen's kappa 0.92; weakest type: semantic) |
| 2026-12-12 | `retrieval/facts_lookup.py`, metric table in `config.yaml`, router facts method, `tests/test_facts_lookup.py` | XBRL number lookup as a third retrieval method: parse company, metric (alias table, about 20 metrics) and period from the question using each company's fiscal calendar; return the newest filed value (older values kept for recasts) and the chunks of that filing that show the number; join the router with weight 2 when company + metric + period are found; evaluate router + facts | Generated code, metric alias table, tests | _fill in_ | Tests on a synthetic store (NVIDIA Q3 FY2027 revenue 115,844; no metric -> nothing; NVIDIA and Microsoft fiscal-year dates). On the 50 questions (strict Recall@10 / MRR, all 48 with evidence): router fixed + tfidf 0.625 / 0.411 -> with facts 0.729 / 0.487; set 2: 0.583 / 0.343 -> 0.708 / 0.483. Some questions lost rank (q03, q16, q22, q43) |
| 2026-12-12 | `classify/doc_type.py`, `scripts/train_doc_classifier.py`, doc_class at ingestion, `tests/test_doc_type.py` | Automatic document classification (A2), minimal version: TF-IDF + logistic regression on chunks, labels from the stored metadata (10-K, 10-Q, press release, annual report, other), document type = majority vote of its chunks; leave-one-company-out evaluation; fill doc_class at ingestion | Generated code, label mapping (Apple's PDF labelled 10-K: its metadata says "10-K as filed"), balanced class weights, tests | _fill in_ | Leave-one-company-out over 57 documents: document accuracy 0.737, chunk accuracy 0.490 (per company: AAPL 0.82, AMD 0.50, INTC 0.82, MSFT 0.58, NVDA 1.00); press releases 19/20 right; most errors are 10-Q -> 10-K (7) and annual report <-> 10-K. Tests: majority vote, no document in both training and test |
| 2026-12-11 | Code reviews, explanations, analysis of results | Review my code and outputs; explain BM25, dense retrieval, RRF, evaluation; analyse failures | Reviews and explanations (no code) | Decided which recommendations to apply | — |

## Corrections of AI output

| Date | What was wrong | How it was found | Fix |
|---|---|---|---|
| 2026-12-10 | PDF fake-bold fix v1 removed too little: Intel text still had doubled letters | `inspect_store.py` output on the real corpus | v2: ignore style differences, tolerance 1.5 pt |
| 2026-12-10 | Tolerance 2.0 pt for the same fix deleted real letters ("collectively" → "colectively") | Tested on the Intel PDF before use | Kept 1.5 pt |
| 2026-12-10 | Download took only the 2 newest 10-Qs, missing the filing with Microsoft's original (pre-recast) figures | Review of the feasibility check | 4 10-Qs per company |
| 2026-12-10 | Feasibility check, Q3 answer: "fell by about $1B" was too precise, because both figures ($678B, $677B) are rounded to whole billions | Review of the draft questions | Reworded to "fell slightly; both figures rounded" |
| 2026-12-10 | Suggested FinanceBench PDFs (2015–2023) are older than the corpus period | Review of the corpus years | Used company annual reports 2025–2026 instead |
| 2026-12-11 | BM25 worked example: hand calculation of IDF("revenue") was wrong (0.18 instead of 0.47) | Exact recomputation in Python before writing the test | Test uses exact values 0.5192 / 1.6293 |
| 2026-12-11 | Evaluation counted a question as found if any one evidence piece was found (overstated multi-evidence questions) | Code review | Added evidence recall and Complete@10 |
| 2026-12-11 | Two evidence quotes contained "..." and could never match | Automatic check of all quotes | Quotes rewritten; matching handles "..." |
| 2026-12-11 | Strict scoring ignored identical text in other filings of the same company | Check of quote occurrences across filings | Added lenient scoring |
| 2026-12-11 | Gold evidence listed one passage per question; many other passages also answer it | Count of matching passages in the gold filing | Pooled relevance judgments |
| 2026-12-11 | Draft judgment: q08 chunk 33634 marked relevant, but it only defines Altera | My verification | Changed to no |
| 2026-12-11 | RRF and router used BM25 without stop-word removal (config still false) | Results review | Config set to true; RRF strict Recall@10 0.542 → 0.583 |
| 2026-12-11 | Draft gold answer q01 contained details not in its evidence quote | Review of the questions | _fill in: fixed / still open_ |
| _add_ | | | |

## Not AI-generated (my own work and decisions)

- Choice of domain, companies and working mode; acceptance or rejection of every AI suggestion.
- Download of the six PDF files and recording of their sources.
- Running all scripts and experiments on my laptop; reading the outputs.
- Verification of relevance judgments (numbers above, marked per row in `eval/pooled_judgments.csv`).
- Verification of the gold answers in `eval/queries.csv`: _in progress — see the `verified_by` column_.
- _add further items_
