# Design decisions

All design decisions in one file. Sources: the ADRs in `docs/adr/` (ADR-001, -004, -008, -009; the numbers 002, 003,
005–007 were never written), the AI usage log (`docs/ai_usage_log.md`), `eval/README.md`, `train/README.md`,
`config/config.yaml` comments and the evaluation reports. Where no reason was recorded anywhere, the entry says
**[reason not recorded]**. Numbers are in `docs/results_summary.md` (§ references below).

Each entry: **Problem** → **Alternatives** → **Choice** → **Reason** → **Limitation** → **Evaluated by**.

---

## Corpus and data

### D01 Domain and companies (ADR-001)
- **Problem:** a legally usable, heterogeneous corpus that supports entities/relations, multi-document questions and
  contradictions, with answers the author can verify.
- **Alternatives:** healthcare (ClinicalTrials.gov + PMC), scientific literature, legal, news, sustainability,
  recruitment, supply chain; within finance, starting with two companies (suggested by the feasibility check).
- **Choice:** SEC EDGAR filings of Apple, Microsoft, NVIDIA, Intel, AMD (all five kept).
- **Reason:** free lawful access without keys; XBRL gives auditor-tagged numbers as independent ground truth; natural
  period / scope / terminology confounds (different fiscal years, segments, GAAP vs non-GAAP). Healthcare rejected
  (needs domain expertise to verify), recruitment rejected (personal data). Why all five instead of two (recorded
  13 Dec from memory): one industry, so shared entities and relations (e.g. TSMC, OpenAI) and cross-company
  comparisons; different fiscal calendars (NVIDIA, Microsoft, Apple vs calendar years) to test period handling; more
  contradiction candidates; still a manageable volume.
- **Limitation:** few genuine contradictions in audited filings; long, table-heavy documents; 5 large US tech
  companies only.
- **Evaluated by:** corpus inspection (`scripts/inspect_store.py`); results summary §1.

### D02 Filing selection
- **Problem:** which filings per company.
- **Alternatives:** 2 vs 4 most recent 10-Qs; all 8-Ks vs results 8-Ks only.
- **Choice:** 2 × 10-K, 4 × 10-Q, 4 results 8-Ks (Item 2.02, EX-99.1 press release), XBRL companyfacts; extra filing:
  AMD 10-K/A.
- **Reason:** 4 10-Qs so that Microsoft's original (pre-recast) figures are in the corpus (correction in the AI log);
  the 10-K/A is a real documented correction (transposed Client percentages) usable as a genuine conflict
  (`docs/provenance.md`). Results 8-Ks only (recorded 13 Dec from memory): the earnings
  releases (EX-99.1) repeat the quarterly numbers of the 10-Qs, so they give real cross-document comparisons and
  contradiction candidates (press release vs filing); other 8-Ks are mostly procedural and would add volume without
  value for the requirements.
- **Limitation:** "most recent" depends on the download date.
- **Evaluated by:** evaluation questions q45, contradiction pairs (results summary §7).

### D03 Third source format: annual-report PDFs
- **Problem:** requirement A1 needs a third format.
- **Alternatives:** FinanceBench PDFs (suggested by the AI) vs the companies' own annual reports.
- **Choice:** 6 company annual-report PDFs (2025–2026), downloaded by `scripts/download_pdfs.py`; one manual download.
- **Reason:** FinanceBench covers 2015–2023, older than the corpus (AI-log correction); the PDFs also give natural
  near-duplicates of the 10-Ks (requirement A3).
- **Limitation:** PDF tables lose column structure; numbers are taken from HTML/XBRL.
- **Evaluated by:** MinHash detects the 10-K/PDF pairs (§4); glued-word metric (ADR-008).

### D04 Data not redistributed; SEC User-Agent from the environment
- **Choice:** `data/` and `models/` are git-ignored; `SEC_USER_AGENT` is read from the environment, the config holds a
  placeholder without an e-mail so downloads stop until it is set.
- **Reason:** filings are downloaded under SEC fair access and not redistributed (`docs/provenance.md`); the contact
  e-mail must never land in git (README, config comment).
- **Limitation:** reproducing needs network access and one manual PDF download.
- **Evaluated by:** fresh-clone test (README).

## Extraction, storage, chunking

### D05 Text extraction and table handling (ADR-004)
- **Problem:** turn inline-XBRL HTML, PDF and XBRL JSON into searchable, citable text.
- **Alternatives:** drop tables; keep tables as flattened rows; chunk XBRL JSON as text.
- **Choice:** remove hidden `ix:header`; keep tables, one row per line as `label | value | value`, stray `$ % ( )`
  merged into numbers; PDF page by page with page offsets; XBRL into a `facts` table, not chunked. No lower-casing,
  stop-word removal or stemming at storage time; section headings attached to chunks.
- **Reason:** most financial facts are in tables; one row per line keeps the number next to its label for BM25 and
  embeddings; storage stays reversible; headings support exact-term queries and citations.
- **Limitation:** Intel has no Item headings in the body; table headers split across chunks (743 of 1,484 table
  chunks start mid-table); PDF glyph noise.
- **Evaluated by:** measured limitations in ADR-004; retrieval of table-quote questions (§3).

### D06 PDF fake-bold and word spacing (ADR-008, AI log)
- **Problem:** doubled letters in the Intel PDF ("rreevveennuuee"); missing word spaces in the Microsoft PDF.
- **Alternatives:** `dedupe_chars` tolerance 1.5 vs 2.0 pt; `x_tolerance` 3 (default), 2, 1.5, 1;
  `x_tolerance_ratio` 0.25, 0.2, 0.15.
- **Choice:** `dedupe_chars(tolerance=1.5)` ignoring style differences; `extract_text(x_tolerance=2)`.
- **Reason:** 2.0 pt deleted real letters ("colectively"); x_tolerance 2 is the only setting that fixes the MSFT
  report (65.2 → 0.1 glued words per 1,000 tokens) without splitting a word on the six PDFs; smaller values split
  "Final y", "Unal ocated".
- **Limitation:** a future PDF with word gaps under 2 pt would still glue words.
- **Evaluated by:** glued-word metric and list of new word boundaries per PDF (ADR-008); unit test with a real-text fixture.

### D07 Storage: SQLite (ADR-004)
- **Choice:** one SQLite file (documents, chunks, facts, entities, relations, MinHash tables).
- **Reason:** standard library, single file, SQL filters on company / form / period for temporal queries.
- **Limitation:** one process, no concurrent writers (the app opens it with `check_same_thread=False`).
- **Evaluated by:** incremental ingestion tests; app upload/remove test (§13).

### D08 Chunking: fixed windows of 250 words, 50 overlap (ADR-004, req. G)
- **Alternatives:** 150/30, 400/80 (measured); sentence- or section-aware chunking (not built).
- **Choice:** 250 / 50.
- **Reason:** simple, deterministic, easy to vary; overlap protects facts at boundaries. Confirmed by req. G: 150/30
  is worse for every method; 400/80 pushes 54.6% of chunks past bge's 512-token limit and lowers dense recall.
- **Limitation:** splits sentences and tables.
- **Evaluated by:** chunk-size experiment (§11).

### D09 Duplicates: SHA-256 for exact, MinHash + LSH for near duplicates
- **Choice:** exact: SHA-256 of normalised text at insert time. Near: MinHash from scratch (5-word shingles, 128
  hashes, 32 × 4 bands, seed 42, threshold 0.8); documents decided by **containment**, chunks by Jaccard; every
  document pair compared.
- **Reason:** containment because a 10-K inside a longer annual report has low Jaccard (Apple pair 0.49–0.52,
  containment 0.85); every document pair compared because LSH is tuned to Jaccard and there are only ~1,600 pairs.
  Why written from scratch rather than with a library (recorded 13 Dec from memory): not required; my own choice, kept after
  discussing a rollback, so that I can explain how near-duplicate detection works; a library (e.g. datasketch) would
  have worked.
- **Limitation:** 5-word shingles miss lightly edited copies (planted 5% edits: recall 0/50 at 0.8, LSH candidates 49/50);
  near-duplicates are detected but not yet used to diversify retrieval (failure analysis §2).
- **Evaluated by:** `scripts/eval_dedup.py`: planted duplicates, estimate vs exact Jaccard, known Apple pair (§4).

## Retrieval

### D10 BM25 from scratch
- **Choice:** standard-library BM25 (k1 1.5, b 0.75, Lucene IDF), incremental add, atomic save; rebuild only when
  chunks are deleted.
- **Reason:** Lucene's IDF is never negative; deletes force a rebuild because removed chunks cannot be taken out of
  the statistics cheaply. Why from scratch (recorded 13 Dec from memory): an exam requirement (B5/B6: at least one
  retrieval algorithm from scratch, with its maths); BM25 because it is the standard lexical baseline and its formula
  can be explained and tested by hand.
- **Limitation:** hyphenated words split (except numbers and form names).
- **Evaluated by:** worked 3-chunk example, same ranking as `rank_bm25`, incremental = full build (tests); EXP-001.

### D11 Query stop-word removal
- **Alternatives:** keep stop words; remove a standard list; tune a list.
- **Choice:** remove NLTK's standard English list (179 words) from queries only; on.
- **Reason:** standard list, not tuned on test questions; strict R@10 0.292 → 0.375. The on/off choice itself was
  made after comparing on the test set, so it is in-sample (ADR-009).
- **Limitation:** can drop a useful word (q01 rank 3 → 6).
- **Evaluated by:** EXP-002, EXP-005.

### D12 Dense model and search
- **Alternatives:** all-MiniLM-L6-v2, bge-small-en-v1.5, bge-base-en-v1.5; exact scan vs HNSW (faiss).
- **Choice:** bge-small-en-v1.5 with the query instruction prefix, normalised vectors, exact numpy scan, GPU if available.
- **Reason:** chosen over MiniLM because of the 512-token limit (AI log). Confirmed by req. G: MiniLM truncates
  99.6% of chunks; bge-base gains nothing in the router and is 2.6× slower; HNSW saves ~0.08 ms per question at
  7,772 vectors, so it is not worth it.
- **Limitation:** 0.7% of chunks are truncated; exact search scales linearly (switch to an ANN index past ~1M chunks).
- **Evaluated by:** EXP-003; embedding and index experiments (§11).

### D13 Fusion: RRF with k = 60
- **Choice:** weighted reciprocal rank fusion, k = 60, top 100 candidates from each method.
- **Reason:** k = 60 is the standard value; the weights (2/1 for exact questions, 0.5/1 otherwise) are first
  guesses, not tuned (ADR-009).
- **Limitation:** equal-weight RRF lets BM25's wrong hits push dense's correct ones out (q08, q15, q22).
- **Evaluated by:** EXP-004.

### D14 Rule-based router, frozen; post-hoc fixes kept apart (ADR-009)
- **Problem:** the router rules were written while reading the 25 test questions; three rules were changed after
  seeing a wrong route on a test question.
- **Alternatives:** keep tuning; separate tuning set; freeze and test on new questions.
- **Choice:** freeze the rules (`router_version: frozen`), report set-1 scores as in-sample, write question set 2
  after the freeze. Three bugs found on set 2 are fixed only in `router_version: fixed`, reported as post-hoc.
- **Reason:** requirement EV4 (no tuning on the test set); a rule change needs a question outside the test set.
- **Limitation:** set-1 router scores are optimistic (strict R@10 0.667 on set 1 vs 0.542 on set 2).
- **Evaluated by:** EXP-006, EXP-008.

### D15 Question-type classifier in the router
- **Alternatives:** rules only; TF-IDF + logistic regression; fine-tuned DistilBERT; fine-tuned bge-small.
- **Choice:** the saved encoder is the best by **validation** (bge-small, seed 43); the router uses **TF-IDF**
  (`classifier: tfidf`).
- **Reason:** model selection by validation only; TF-IDF was chosen for the router after seeing it is clearly better
  on the 25 test questions (0.80 vs ~0.55 accuracy) — a post-hoc decision, stated as such. The likely cause of the
  encoders' drop: training questions are AI-written in a different style from the test questions.
- **Limitation:** test is 25 questions (±0.1); the classifier only sets BM25/dense weights (exact vs other).
- **Evaluated by:** EXP-007; router with TF-IDF in EXP-008.

### D16 XBRL facts lookup as a third retrieval method
- **Choice:** parse company, metric (alias table, 25 metrics) and period (each company's fiscal calendar) from the
  question; return the newest filed value and the chunks of that filing showing the number; join the router with
  weight 2 only when company + metric + period are all found.
- **Reason:** most numeric questions are answered exactly by XBRL; the newest filed value handles recasts (older
  values kept). Metric table written without tuning on the test questions. Why weight 2 (recorded 13 Dec from memory): so that the
  official XBRL value outranks text passages when company, metric and period are all found in the question; set
  equal to the BM25 exact-term weight (2.0) for simplicity; not tuned.
- **Limitation:** "restructuring" picks Intel's `RestructuringCharges` (3,969) rather than the note total (4,294); not
  swapped because that would be a fix made after seeing a test result. Free cash flow is not tagged by any company.
- **Evaluated by:** EXP-008 (strict R@10 0.625 → 0.729).

### D17 Multi-step retrieval: rule-based decomposition, kept for inspection
- **Alternatives:** LLM decomposition; rule-based split by companies, periods and comparison words.
- **Choice:** rule-based split; each sub-question searched with the router + facts; results interleaved. Not used for
  the answer's evidence; shown in the app's "Multi-step trace".
- **Reason:** rules over an LLM (recorded 13 Dec from memory): the "minimal version first" rule; deterministic and testable;
  no extra LLM call per sub-question on a laptop. In the ablation it gave no gain (the router + facts
  already found both sides).
- **Limitation:** false split on "than" (q32 loses its evidence).
- **Evaluated by:** EXP-009; evidence-dependency test (§10).

### D18 Retrieval scoring: strict and lenient, evidence recall, pooled judgments
- **Problem:** one gold passage per question; identical text in other filings; multi-evidence questions.
- **Choice:** strict (listed filing) and lenient (any document of the company) scoring; EvR@10 and Complete@10 in
  addition to Recall@10 / MRR; pooled relevance judgments (top 5 of every method), drafted by AI and verified by the
  author; judgments located by quote so they survive re-chunking; a `piece` column so one chunk cannot complete
  several evidence pieces.
- **Reason:** AI-log corrections: "any piece found" overstated multi-evidence questions; strict scoring ignored
  identical text in other filings; many other passages also answer a question; re-chunking would silently drop the
  judgments (audit).
- **Limitation:** only part of the questions are judged; 89 of the 225 judgments are not verified by the author
  (set 1: 2 "yes" + 15 "no"; set 2: 72 "yes"); scores are also reported with verified judgments only (D36).
- **Evaluated by:** test `test_eval_judgments.py`; re-chunked copy keeps all 113 judgments.

## Evaluation data

### D19 Held-out evaluation set and separate training data (EV4)
- **Choice:** `eval/queries.csv` is never used to train or tune; training questions for the classifier are written
  from randomly sampled corpus passages, with evaluation evidence excluded and a leak check (cosine > 0.85 or ≥ 5
  shared consecutive words).
- **Reason:** requirement EV4 (`eval/README.md`, `train/README.md`).
- **Limitation:** router and stop-word setting are exceptions (D11, D14); evaluation questions and training
  questions were AI-drafted.
- **Evaluated by:** `tests/test_train_split.py`; 29 of 449 training questions removed; human label check 92.9% (kappa 0.92).

### D20 Gold-answer verification protocol
- **Problem:** independent, checkable ground truth for 50 questions within the deadline.
- **Alternatives:** write the questions and answers myself; AI drafts verified by me; AI drafts verified by me and a
  second person.
- **Choice:** questions, reference answers and evidence quotes drafted by AI (set 2 from plain-text search, without the
  system's retrieval, after the router freeze; training-source chunks excluded; leak-checked); every evidence quote
  checked automatically against the corpus; every reference answer verified once by me against the filings
  (`verified_by`, `verified_on`); numbers of set 2 cross-checked against XBRL; a gold answer is never edited to match
  system output.
- **Reason:** time; the automatic quote check and my verification catch wrong evidence and wrong answers
  (`eval/README.md`, corrected 13 Dec: it first described a process with self-written questions and a second check,
  which did not happen).
- **Limitation:** all questions AI-drafted; one checker, no second human check.
- **Evaluated by:** automatic quote check (every quote found in the corpus); review sheets `eval/review_set1.md`,
  `eval/review_set2.md`.

## Classifiers and extraction

### D21 Document classifier: minimal TF-IDF + logistic regression
- **Choice:** chunk classifier with balanced class weights, document type = majority vote, labels from stored
  metadata, leave-one-company-out evaluation; Apple's PDF labelled 10-K.
- **Reason:** balanced weights because a 10-K has ~170 chunks and a press release ~9; Apple's PDF metadata says
  "10-K as filed". Why a minimal version (recorded 13 Dec from memory): the deadline and the "minimal version first" rule;
  the brief requires the tasks to be performed, not a quality level; the minimal version was measured, and the
  measurement decided its role.
- **Limitation:** 10-K, 10-Q and annual report blur together (document accuracy 0.737, chunk 0.490); "other" never
  predicted; stored `doc_class` comes from a model trained on the same documents.
- **Evaluated by:** leave-one-company-out (§5).

### D22 NER and relations: pretrained spaCy + sentence patterns
- **Choice:** `en_core_web_sm`, no training; patterns for reports / acquires / partners_with; document company as
  subject when no ORG precedes the trigger; table rows with "|" skipped.
- **Reason** (recorded 13 Dec from memory): the deadline and the "minimal version first" rule (the AI log calls it the
  "minimal" version of A4/A5); the brief requires the tasks to be performed, not a quality level; the minimal version
  was measured, and the measurement decided its role (relations are not used as answer facts).
- **Limitation:** precision 0.175 on 40 hand-labelled relations: table text without "|", bullet fragments as ORG,
  loose triggers, changes read as totals.
- **Evaluated by:** random sample of 40 relations labelled by the author (§6).

## Contradiction detection

### D23 Two-layer contradiction module with a fixed label order
- **Problem:** separate real conflicts from differences in period, entity, scope, terminology, rounding or recast.
- **Alternatives:** NLI alone; cosine similarity baseline; rules then NLI.
- **Choice:** layer 1 on XBRL facts; layer 2 rules entity → period → scope → rounding/recast → NLI
  (`nli-deberta-v3-small`). Scope label added (author's idea). v1 is official; v2 (terminology step) is kept beside it.
- **Reason:** without rules NLI calls 8 of 9 period pairs and 4 of 5 entity pairs "genuine"; v1 kept official so the
  result is reproducible; v2 was built after seeing the v1 errors.
- **Limitation:** only the first amount of each statement is read (first table column); bare numbers without "$" or
  comma are not amounts (c33); NLI on table rows is unreliable and not symmetric.
- **Evaluated by:** 46 pairs (38 real, 8 synthetic) against NLI alone and cosine (§7).

### D24 Terminology label definition narrowed
- **Choice:** terminology = the same metric under a different name or basis, values differing beyond rounding;
  different metrics → none. c26 relabelled none.
- **Reason:** c26 (operating vs net income) showed the written definition included different metrics (AI-log correction).
- **Limitation:** a post-hoc label change; both versions of the results are reported.
- **Evaluated by:** §7, both label versions.

## Generation and verification

### D25 Local LLM via Ollama: qwen3:4b, structured JSON
- **Alternatives:** qwen3:1.7b, qwen3:8b (measured); hosted APIs [not considered in the records].
- **Choice:** qwen3:4b, think off, temperature 0, seed 42, `num_ctx` 8192, top 8 router chunks + XBRL fact lines as
  E1..En, JSON schema with fact/inference claims citing E-ids; one retry on invalid JSON or a failed call.
- **Reason:** think off for speed and clean JSON; num_ctx 8192 because Ollama's default context silently truncates
  the prompt; seed because temperature 0 alone gave different outputs (config comments). Req. G confirmed k = 8,
  num_ctx 8192 and the 4B model (1.7B and 8B scored lower on the automatic score). Why qwen3:4b initially (recorded
  13 Dec from memory): free and local (no paid API); fits the 8 GB GPU with an 8K context (model 3.9 GB); JSON output
  support (Ollama's schema-constrained format); Qwen3 has 1.7B / 4B / 8B in one family, so a clean model-size
  experiment; FinBERT rejected (an encoder, cannot generate answers).
- **Limitation:** output is reproducible only on the same Ollama version; the truncation warning reads the
  post-truncation token count.
- **Evaluated by:** answer quality (§10), req. G (§11).

### D26 Verifier without an LLM
- **Alternatives:** LLM self-check; NLI alone; citation presence; rule-based checks + NLI.
- **Choice:** per claim, only its cited evidence: numbers (0.5% fact, 1% inference incl. ratios/differences),
  periods (text or fiscal label of the cited period end), companies, NLI on cited lines; verdict supported /
  uncertain / unsupported. Thresholds fixed in the config before evaluation; frozen after fixes on 3 development
  questions (contradiction scored only on lines holding the claim's numbers; percentages never amounts; answer text
  built from supported claims).
- **Reason:** an independent check that does not share the generator's failure modes [beyond this, reason not
  recorded]; the development fixes followed concrete wrong rejections on the dev questions (AI log).
- **Limitation:** values matched "somewhere" (number, period and metric not aligned); fixed tolerance ignores how
  precisely a number is written; 48-line cap for NLI; labels such as "average quarter" not checked.
- **Evaluated by:** 60 claims, four methods, strata, sensitivity (§8). LLM self-check reached F1 0.27, NLI alone 0.78,
  the verifier 0.76.

### D27 "Uncertain" counts as flagged
- **Choice:** in the verifier evaluation, uncertain = flagged; in the answer, uncertain claims are removed.
- **Reason:** decided before the results were seen (task specification, `scripts/eval_verifier.py`).
- **Limitation:** causes most false positives on real claims and 9 of 10 wrong abstentions; the alternative rule is
  reported as a secondary analysis (F1 0.81).
- **Evaluated by:** sensitivity table (§8).

### D28 One retry round on a coverage gap
- **Choice:** if a company named in the question has no supported claim, or a comparison has no supported inference,
  retrieve once more (one sub-query per missing company), regenerate, verify again (`max_retries: 1`).
- **Reason** (recorded 13 Dec from memory): each round costs another generation (median 6.1 s in the official run;
  whole answer median 8.7 s, §12); a fixed limit avoids endless loops; minimal version first. Kept after the
  ablation, which showed a small gain.
- **Limitation:** the second answer replaces the first, so supported claims can be lost (mq01, q41).
- **Evaluated by:** seeded retry ablation (§9): helped 4, hurt 2, false abstention 12/45 → 10/45.

### D29 Official answer run and reproducibility
- **Problem:** at temperature 0 without a seed, answers varied between runs (11 of 37 never-retried questions).
- **Choice:** `generation.seed: 42`; seeded run1 is the official source of answer-level results; the frozen unseeded
  run stays the source of the 30 hand-labelled verifier claims. After Ollama auto-updated to 0.40.22, generation
  variants are compared against a 3-run noise band.
- **Reason:** run1 = run2 on 50/50 under 0.40.21; the verifier labels and evidence ids refer to the frozen run
  (`eval/README.md`).
- **Limitation:** under 0.40.22 seed 42 no longer reproduces run1 (22/50 identical).
- **Evaluated by:** run1 vs run2, reruns (§9).

## Evaluation of answers

### D30 Human labels plus an automatic key-number score; basic RAG baseline
- **Choice:** author labels per question (correct / partial / incorrect / correct_abstain / wrong_abstain /
  should_have_abstained); automatic score = share of gold key numbers in the answer (0.5% tolerance); baseline = same
  generator with dense top 8 and no verifier.
- **Reason:** the automatic score scales to the req.-G variants; its agreement with human labels is measured (24/33,
  reliable at 0 and 1).
- **Limitation:** automatic score covers 28 of 45 answerable questions; rounded numbers miss the tolerance.
- **Evaluated by:** agreement table (§10).

### D31 Evidence-dependency test (requirement D)
- **Choice:** leave-one-document-out on the saved evidence of run1, compared with a control run on the full evidence;
  automatic criterion plus a reading of the claims.
- **Reason:** no new retrieval, so only the evidence changes; a control because Ollama 0.40.22 is not deterministic.
- **Limitation:** claim counting is wrong in both directions (duplicated text; wrong-but-supported answers).
- **Evaluated by:** 18 questions, 68 runs (§10).

## Demo app

### D32 Streamlit app with incremental upload and removal
- **Choice:** Streamlit; indexes loaded once and cached; BM25 and dense support `add_chunks` / `remove_chunks`;
  uploads marked `uploaded` so only they can be removed; spaCy loaded only on upload; free RAM shown with a warning
  below 2 GB; warm-up button sends the same options as the answer call (num_ctx, temperature, seed, keep_alive 60m).
- **Reason:** removal must never delete evaluation documents; 2 GB because run2 crashed at 2.1 GB free; the warm-up
  without num_ctx loaded the model at 4,096 so the first question had to reload it. Why Streamlit (recorded 13 Dec from memory):
  pure Python (no web front-end to write); the quickest way to a working UI; the brief says a simple interface is
  sufficient.
- **Limitation:** memory: 5.2 GB for the app plus 3.9 GB for the model on a 15.2 GB laptop.
- **Evaluated by:** browser test on an isolated database copy (§13); `tests/test_demo.py`.

## Added 14 Dec: decisions not recorded earlier

### D33 Conflicts in an answer come from the contradiction module, not from the LLM
- **Problem:** requirement E asks for conflicting evidence to be shown separately in every answer; the generator could
  be asked to list conflicts itself.
- **Alternatives:** let the LLM list conflicts in its JSON output; run the contradiction module on the evidence.
- **Choice:** the contradiction module (v1) runs on evidence pairs of the same company that name the same metric (alias
  table), at most 10 pairs, and only pairs where at least one item is cited by a claim. Label `genuine` → "Conflicts";
  any other difference label → "Explained differences" with the label as the reason.
- **Reason** (recorded 14 Dec from memory): the 4B model is not reliable at judging conflicts, while the module was
  evaluated separately (0.935 on 46 pairs, NLI alone 0.261); restricting to pairs with a cited item keeps uncited,
  irrelevant comparisons out of the answer.
- **Limitation:** inherits the module's limits (first table column, NLI on table rows): the false SG&A conflict on a
  development question; quarter-vs-year pairs still appear as explained differences.
- **Evaluated by:** contradiction evaluation (results summary §7); development questions (AI usage log, answer
  generation rows).

### D34 Ollama server settings for memory and the demo
- **Problem:** Ollama used about 12.5 GB of RAM while the app and a batch job ran, one run crashed with 2.1 GB free,
  and the model unloaded after 5 minutes idle, so the next question had to reload it.
- **Alternatives:** keep the defaults; a smaller context; a smaller model; server settings.
- **Choice:** `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_KEEP_ALIVE=1h` (user environment
  variables), plus `keep_alive: 60m` sent with every request.
- **Reason** (recorded 14 Dec from memory): the system answers one question at a time, so parallel request slots
  (each reserving its own context memory) are not needed; one loaded model is enough; keep-alive avoids a reload of
  about a minute in the middle of the demo.
- **Limitation:** machine-level settings outside the repository (documented in the README); they need an Ollama
  restart to take effect.
- **Evaluated by:** `ollama ps` after the change: `qwen3:4b` 3.9 GB, 100% GPU, context 8192; app memory test
  (results summary §13).

### D35 The app uses the evaluated configuration, not the post-hoc improvements
- **Problem:** two post-hoc versions score better than the official configuration: the fixed router (three bugs found
  on set 2) and contradiction v2.
- **Alternatives:** (A) keep the evaluated configuration in the app; (B) a separate demo configuration with
  `router_version: fixed`.
- **Choice:** A. The app runs `router_version: frozen` (+ TF-IDF + facts) and `contradiction_version: v1`; the
  post-hoc versions stay selectable in the config and are reported separately.
- **Reason** (recorded 14 Dec from memory): the demo must match the reported results (human labels, verifier
  evaluation, requirement G and the dependency test were all produced with this configuration); the post-hoc scores
  come from the same test data that revealed the bugs, so they are optimistic.
- **Limitation:** the three known router bugs are visible in the app ("latest 10-K", "which companies", product names
  such as "iPhone").
- **Evaluated by:** tag `v1.0-evaluated`; EXP-008 and contradiction results show both versions.

### D36 Unverified relevance judgments reported as bounds
- **Problem:** 89 of 225 pooled relevance judgments (72 of them in set 2, all "yes") were drafted by AI and not
  verified by the author, but the official retrieval scores use all of them.
- **Alternatives:** verify the remaining rows; drop them; report the scores both ways.
- **Choice:** keep all judgments for the official scores, add `--verified-only`, and report the verified-only score as
  a lower bound and the official score as an upper bound.
- **Reason** (recorded 14 Dec from memory): set 1 does not change and set 2 drops by at most 0.08 Recall@10 (strict),
  with a similar drop for every method, so the comparison of methods holds; verifying 72 more rows did not fit the
  remaining time.
- **Limitation:** the absolute set-2 retrieval level is uncertain within that range.
- **Evaluated by:** `eval/results/retrieval_verified_only.txt`; results summary §3 (sensitivity).

### D37 Rules for labelling answer quality
- **Problem:** labels must be consistent across 50 questions and comparable with the automatic score.
- **Alternatives:** label by the full gold answer (every value in it); label by what the question asks.
- **Choice:** judge the final answer only, against what the question asks; context values in the gold answer that the
  question does not ask for (e.g. the prior-year figure) are not required; a wrong period, a stale number or a wrong
  company or metric = incorrect; right but incomplete, or one wrong detail = partial; in doubt, the stricter label.
- **Reason** (recorded 14 Dec from memory): consistency, and a definition of "correct" that matches the user's
  question rather than the drafting of the gold answer.
- **Limitation:** one rater; the automatic score counts every gold number, so the two disagree in between (e.g. q09,
  q16, q33, q34 are correct by this rule but score below 1 automatically).
- **Evaluated by:** `eval/answer_review.md`, `eval/answer_human.csv`; agreement table (results summary §10, 24/33).

### D38 Release freeze and audit triage
- **Problem:** changes after the evaluation (audit findings, app polish, documentation) must not silently change the
  reported results.
- **Alternatives:** keep changing `main`; freeze and accept only changes that cannot alter results.
- **Choice:** tag `v1.0-evaluated` (commit 5e439cf) as the evaluated system. From the code audit, fix only issues that
  break the demo or risk data (upload period validation, facts reload after upload/remove, impossible dates, upload
  flag in one transaction, protection of answer folders, offline test skip); skip refactors of evaluated code.
  Presentation changes come after the tag.
- **Reason** (recorded 14 Dec from memory): every reported number must trace to a named version (the answer runs cannot be re-run identically on the later
  Ollama version; see `README.md` §10); a
  refactor of evaluated code brings risk without benefit before submission.
- **Limitation:** the skipped refactors (duplicated period check and fact loop, dead code) remain.
- **Evaluated by:** after the fixes, retrieval and contradiction outputs identical to the saved results (apart from
  timings); 120 tests; live app test 15/15 on an isolated copy.