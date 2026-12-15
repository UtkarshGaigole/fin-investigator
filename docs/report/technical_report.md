# Intelligent Multi-Document Investigation System for SEC Filings
### Technical report — MSc NLP Examination WS2026

**Author:** Utkarsh Gaigole, M.Sc. Applied Data Science and Artificial Intelligence, SRH University Heidelberg\
**Repository:** github.com/UtkarshGaigole/fin-investigator — evaluated version: tag `v1.0-evaluated` (commit 5e439cf)\
**Date:** December 2026

---

## Abstract

This project builds an investigation system for the public filings of five technology companies (Apple, Microsoft,
NVIDIA, Intel, AMD). It reads three document formats (inline-XBRL HTML filings, company PDFs and XBRL
financial data), retrieves evidence with three methods selected by a rule-based router (BM25 implemented from
scratch, dense retrieval with bge-small, and a structured XBRL number lookup), writes answers with a local 4-billion-
parameter LLM as cited, typed claims, and checks every claim with an independent verifier that does not use an LLM.
A contradiction module separates genuine conflicts from differences in reporting period, entity, scope, terminology,
rounding and later recasts.

On 50 verified test questions, the full pipeline (including retrieval additions made after the held-out set was
seen) beats a basic RAG baseline on an automatic key-number score (0.48 vs 0.34 before verification) and abstains correctly on all 5 unanswerable questions (basic RAG: 3 of 5).
By human labels, 15 of 45 answerable questions are fully correct and 5 partly correct (accuracy 0.39; 0.50 on the
questions it answered). The contradiction module reaches 0.935 accuracy on 46 verified pairs, against 0.261 for NLI
alone and 0.152 for a similarity baseline. On 60 test claims (30 of them with planted errors), the verifier catches 79% of the unsupported claims, while
asking the LLM to check itself catches 15%. The evaluation also shows clear weaknesses: multi-hop questions are not solved (0 of 9),
the verifier checks that values are present but not that number, metric and period belong together, and the
verifier causes 9 of the 10 wrong abstentions. These failures are analysed in detail and lead to concrete
recommendations.

---

## 1. Introduction

### 1.1 Problem

Financial analysts, auditors and students often need answers that are spread across several filings: a number in a
quarterly report, its explanation in an annual report, and the same figure, rounded, in a press release. Filings of
different companies cover different fiscal periods, report segments next to consolidated totals, and sometimes
restate earlier numbers. A useful system must therefore do more than find a passage and paraphrase it. It must
connect evidence across documents, tell a real conflict from a difference in period or definition, show where every
fact comes from, and say clearly when the evidence is missing.

### 1.2 Why a basic RAG pipeline is not enough

A basic retrieval-augmented generation (RAG) pipeline (Lewis et al., 2020) retrieves a few passages and lets an LLM write an answer. In
this domain it fails in predictable ways:

- **Periods.** Filings place several periods side by side (quarter, nine months, prior year). A language model easily
  takes the wrong column, and nothing in plain RAG checks it.
- **Exact terms and numbers.** Dense retrieval blurs exact numbers and form names ("10-K", "Item 1C").
- **Conflicts.** Two statements about the "same" revenue may differ because of the period, the entity, the scope
  (segment vs total), the terminology (GAAP vs non-GAAP) or a recast. Semantic similarity cannot tell these apart.
- **Trust.** The generator's own judgement of its answer is not a check. In this project, asking the LLM whether a
  claim is supported found only 15% of the unsupported claims (Section 6.5).

### 1.3 What the system does

The system answers free-text questions about the corpus and presents the result in separate sections: supported
facts, supported inferences, conflicting evidence, explained differences, uncertain claims, rejected claims (with the
reason), missing information, and a decision (accept, partial or abstain). Every factual claim cites numbered evidence
items with company, form, period, section or page and accession number. A Streamlit application lets the examiner
upload documents, ask unseen questions, inspect the evidence and compare retrieval strategies.

**Target users:** financial analysts and students who need traceable, cross-document answers from company filings.
**Boundary:** the system answers from the corpus only. It gives no investment advice and does not use outside
knowledge.

---

## 2. Dataset and provenance

### 2.1 Sources and scope

| | |
|---|---|
| Companies | Apple (CIK 320193), Microsoft (789019), NVIDIA (1045810), Intel (50863), AMD (2488) |
| Per company | 2 most recent 10-Ks, 4 most recent 10-Qs, 4 most recent results 8-Ks (EX-99.1 press releases), XBRL companyfacts |
| Extra filing | AMD 10-K/A (transposed percentages in the original 10-K), added on 12 Dec 2026 |
| Third format | 6 PDFs: 4 annual reports (AMD, NVIDIA, Intel from investor-relations sites; Microsoft's annual report, form ARS, from SEC EDGAR), a PDF copy of Apple's 10-K, and Microsoft's 8-K segment recast (saved by hand in a browser) |
| Download | corpus frozen as v1 on 10 Dec 2026; every file recorded with URL, SHA-256 and time in `data/raw/manifest.jsonl` |

The final store holds **62 documents** (51 HTML: 10 × 10-K, 1 × 10-K/A, 20 × 10-Q, 20 × 8-K press releases; 6 PDFs;
5 XBRL JSON files), **7,772 text chunks** and **139,104 XBRL facts**. Microsoft has 13 documents because of its two
PDFs. One known metadata error: the 8-K recast PDF is stored with the form type "annual report PDF" (the type given to
all PDFs), so answers cite it under that label; its accession number and content are correct.

### 2.2 Legal access and licensing

SEC filings are public and were downloaded through the SEC's APIs under its fair-access policy (U.S. Securities and
Exchange Commission, n.d.) (declared User-Agent,
rate limit, no API key). The PDFs are company publications, freely downloadable and used locally for academic
research. Neither is redistributed in the repository; the download scripts reproduce the corpus
(`docs/provenance.md`). The only personal data are executives' names published in the filings.

### 2.3 Why this corpus can demonstrate the requirements

- **Different fiscal calendars** (Apple September, Microsoft June, NVIDIA late January, Intel and AMD December)
  create natural period confounds.
- **Segment vs consolidated figures** and **GAAP vs non-GAAP** create scope and terminology confounds.
- **The same numbers appear in press releases, 10-Qs/10-Ks and XBRL**, which gives cross-checks and natural
  near-duplicates.
- **Restatements and recasts** (e.g. Microsoft's segment recast, AMD's 10-K/A) give genuine and apparent conflicts.
- **The companies name each other** as suppliers, customers and competitors, which supports relationship questions.
- **XBRL** provides auditor-tagged numbers that serve as an independent check of answers.

### 2.4 Limitations and biases

Five large US technology companies only; results do not generalise to other sectors. Audited filings rarely
contradict themselves, so part of the contradiction test set is synthetic and labelled as such. Company-written
text presents the company favourably. XBRL companyfacts include only standard-taxonomy concepts. "Most recent" depends
on the download date.

---

## 3. System architecture

### 3.1 Data flow

![Figure 1. System architecture and data flow](arch.png)

*Figure 1. System architecture and data flow.*

### 3.2 Components

| Component | Module | Responsibility |
|---|---|---|
| Acquisition | `acquisition/` | SEC EDGAR client (submissions, filing index, companyfacts) |
| Ingestion | `ingestion/` | format detection, loaders, cleaning, chunking with section and page offsets |
| Store | `store/` | SQLite metadata store, exact duplicates, restatement candidates |
| Deduplication | `dedup/` | MinHash + LSH near-duplicates (from scratch) |
| Classification | `classify/` | document-type classifier; question-type classifier |
| Extraction | `extraction/` | spaCy entities; pattern relations |
| Retrieval | `retrieval/` | BM25 (from scratch), dense, RRF fusion, router, XBRL facts lookup, multi-step decomposition |
| Contradiction | `contradiction/` | numeric layer on XBRL; rule + NLI layer on statements |
| Generation | `generation/` | evidence numbering, Ollama call with JSON schema, code checks |
| Verification | `verification/` | claim verifier and answer-level decision |
| App | `app/app.py`, `demo.py` | Ask, Compare retrieval, Documents (upload/remove) |

All settings are in `config/config.yaml`. The code has 10 sub-packages, 21 command-line scripts and 120 unit tests.

### 3.3 Bottlenecks

Generation dominates the answer time (median 6.1 s of 8.7 s). Memory is the second constraint: the app needs about
5.2 GB of RAM and the model 3.9 GB of GPU memory on a 15.2 GB laptop. Re-chunking the corpus, including entity extraction and MinHash, takes about 6.5 minutes; the splitting step alone was
not timed separately.

---

## 4. Methods and design rationale

Each important decision is recorded in `docs/decisions.md` (38 entries, D01–D38: problem, alternatives, choice,
reason, limitation, evaluation). This section summarises the methods and the main reasons; Section 4.8 lists the
operational and evaluation decisions D33–D38.

### 4.1 Document processing (requirement A)

**Formats (A1).** Inline-XBRL HTML (hidden `ix:header` removed), PDF (page by page, with page offsets) and XBRL
companyfacts JSON (stored as a `facts` table, not chunked).

**Preprocessing and text representation (A8).** Tables are kept, one row per line as `label | value | value`,
because most financial facts are in tables and keeping the number next to its label helps both BM25 and embeddings.
No lower-casing, stemming or stop-word removal at storage time, so the stored text stays faithful and citable. Two
PDF problems were found by inspecting real output and fixed with measured settings:

- *Fake bold:* the Intel PDF prints letters twice ("rreevveennuuee"). `dedupe_chars(tolerance=1.5)` removes the
  doubles; 2.0 pt also deleted real double letters.
- *Glued words:* the Microsoft PDF lost word spaces. Of 7 settings, only `x_tolerance=2` fixed it (65.2 → 0.1 glued
  words per 1,000 tokens) without splitting real words.

**Chunking.** Fixed windows of 250 words with 50 words of overlap, each chunk with document, section, page and
character offsets, so that every answer can cite its exact place. The size was confirmed experimentally (Section 8).

**Metadata (A6).** One SQLite database holds documents (company, form, period, source, format, predicted class,
upload flag), chunks, facts, entities, relations and duplicate pairs. Metadata drives the router's company and period
filters and the contradiction module's period and entity rules.

**Duplicates (A3).** Exact duplicates: SHA-256 of the normalised text at insert time. Near-duplicates: MinHash with
locality-sensitive hashing, implemented from scratch:

- Each text becomes a set of overlapping 5-word shingles (Broder, 1997; Leskovec et al., 2014). Similarity is the Jaccard index
  J(A, B) = |A ∩ B| / |A ∪ B|.
- 128 hash functions h(x) = (a·x + b) mod (2⁶¹ − 1). For each function, the signature keeps the minimum hash over the
  shingles. For one random function, P[min h(A) = min h(B)] = J(A, B), because the minimum over A ∪ B is equally
  likely to be any element, and both sets share that minimum exactly when the element is in A ∩ B. The share of
  agreeing signature positions therefore estimates J.
- LSH splits the 128 values into 32 bands of 4. Two items become candidates if any band matches completely, with
  probability 1 − (1 − s⁴)³² for similarity s (≈ 0.996 at s = 0.63).
- Documents are compared by **containment** (share of the smaller document inside the larger), because a 10-K inside
  a longer annual report has a low Jaccard index (Apple: Jaccard 0.52, containment 0.85). Chunks use Jaccard ≥ 0.8.

MinHash was not required to be written from scratch; it was implemented by hand so that the author can explain it,
and a library such as `datasketch` would have worked.

**Document classification (A2).** TF-IDF and logistic regression (scikit-learn; Pedregosa et al., 2011) on chunks with balanced class weights; the document
type is the majority vote of its chunks (10-K, 10-Q, press release, annual report, other). Uploaded documents receive
their class at ingestion.

**Entities and relations (A4, A5).** Pretrained spaCy `en_core_web_sm` (Honnibal et al., 2020) (ORG, MONEY, DATE, PERCENT, PRODUCT, GPE) and
sentence patterns for three relation types: *reports* (company + metric + amount), *acquires* and *partners_with*.
These are minimal versions by design; their measured precision decided their role (Section 6.3).

**Incremental addition (A7).** A new document is ingested on its own: chunks, duplicates, class, entities and
relations are computed only for it. The BM25 index adds the document's terms (N, document frequencies and average
length update automatically), and the dense index encodes only the new chunks. A unit test checks that incremental
BM25 gives the same scores as a full rebuild. In the app, an upload is searchable after an index update of 0.03 s,
and "remove uploaded documents" restores the evaluation corpus.

### 4.2 Adaptive retrieval (requirement B)

Three retrieval methods are combined by a router (B1–B3).

**BM25, implemented from scratch (B5, B6).** BM25 (Robertson & Zaragoza, 2009; Manning et al., 2008) ranks a passage D
for a query Q by

score(D, Q) = Σ_{q ∈ Q} IDF(q) · tf(q, D) · (k₁ + 1) / [ tf(q, D) + k₁ · (1 − b + b · |D| / avgdl) ]

with IDF(q) = ln(1 + (N − n(q) + 0.5) / (n(q) + 0.5)).

- tf(q, D) is how often term q occurs in D; N is the number of chunks; n(q) the number of chunks containing q.
- IDF gives rare terms more weight ("Mobileye" says more than "company"). The "1 +" (Lucene variant) keeps IDF
  positive even for very common terms.
- k₁ = 1.5 controls saturation: the tenth occurrence of a term adds much less than the second.
- b = 0.75 controls length normalisation: |D| / avgdl compares the chunk's length with the average, so long chunks do
  not win just by containing more words (b = 0: no normalisation; b = 1: full).

*Worked example.* N = 3 chunks; "revenue" occurs in 2, so IDF = ln(1 + 1.5 / 2.5) = ln 1.6 = 0.470. A chunk with
tf = 2, length 10 and average length 12: length factor = 1 − 0.75 + 0.75 · 10/12 = 0.875; term part
= 2 · 2.5 / (2 + 1.5 · 0.875) = 5 / 3.3125 = 1.509; score = 0.470 · 1.509 = 0.709.

The tokenizer keeps numbers with separators ("92,279", "3.5") and form names ("10-k") whole, because they carry the
exact terms of financial questions. Stop words are removed from queries only (NLTK's standard English list; Bird et al., 2009). The
implementation was checked against a hand-computed 3-chunk example and gives the same ranking as `rank_bm25`.

**Dense retrieval (B2).** `BAAI/bge-small-en-v1.5` (Xiao et al., 2023), a transformer encoder, maps chunks and questions to normalised
384-dimensional vectors; similarity is the cosine (a dot product). Questions get the model's query instruction prefix.
Search is an exact scan over all vectors (Section 8 shows an approximate index is not worth it at this size).

**XBRL facts lookup (third method).** For numeric questions, the router parses the company, a metric (an alias table
of 25 metrics, e.g. "net sales" = revenue) and a period (using each company's fiscal calendar), and returns the
official XBRL value plus the chunks of that filing that show the number. It joins the fusion with weight 2 only when
company, metric and period are all found. The newest filed value is used, which handles recasts.

**Fusion.** Weighted reciprocal rank fusion (RRF; Cormack et al., 2009) over the top 100 candidates of each method:
score(c) = Σ_m w_m / (k + rank_m(c)), with k = 60. RRF uses ranks, not scores, because BM25 scores and cosine
similarities are on different scales. Example: rank 1 in BM25 (w = 0.5) and rank 3 in dense (w = 1):
0.5 / 61 + 1 / 63 = 0.0241.

**Router (B3, B4).** The router sets weights and filters from the question:

- an *exact-terms* signal: in the frozen design a rule (quoted text, "Item"/"Note" references, form names); in the
  system as run, a TF-IDF question-type classifier (seven types: exact, semantic, temporal, relational, multi_hop,
  contradiction, unanswerable), added after set 2 was seen (post-hoc). Exact → BM25 weight 2, dense 1; otherwise
  BM25 0.5, dense 1;
- a named company → company filter; a year or quarter → date filter on the reporting period; "latest" → newest
  filing;
- company + metric + period → facts lookup with weight 2 (also added after set 2 was seen; post-hoc).

This covers exact-terminology queries (BM25 weight, tokenizer), semantic queries (dense), temporal queries (period
filters, fiscal calendars, facts) and relationship-oriented queries (dense retrieval + company filters). The weights are first
guesses, not tuned. The router's rules were written while reading the first 25 test questions, so their scores on
those questions are in-sample. The rules were therefore **frozen**, and a second question set was written after the
freeze (Section 5.2). Three bugs found on the second set are fixed only in a separate "fixed" version, reported as
post-hoc; the system uses the frozen rules, combined with the TF-IDF classifier and the facts lookup.

### 4.3 Transformer-based components (requirement C)

| Task (brief's list) | Use in the system | Model | Trained? |
|---|---|---|---|
| Intent classification | question type → router weights | DistilBERT (Sanh et al., 2019) and bge-small, fine-tuned; baseline TF-IDF + logistic regression | **fine-tuned** |
| Semantic similarity | dense retrieval | bge-small-en-v1.5 | pretrained |
| Natural language inference | contradiction module and verifier | `cross-encoder/nli-deberta-v3-small` (DeBERTa-v3; He et al., 2023) | pretrained (NLI) |

**Fine-tuning method.** 420 training questions (60 per type) were drafted by AI from randomly sampled corpus passages,
with the evaluation evidence excluded and a leak check against the test questions (cosine > 0.85 or ≥ 5 shared
consecutive words; 29 of 449 removed). The author checked 70 labels by hand: 92.9% agreement, Cohen's κ = 0.92 (Cohen, 1960). A
classification layer was trained on top of each encoder with cross-entropy loss, up to 20 epochs, learning rate
5 × 10⁻⁵, 10% warm-up and early stopping on validation macro-F1 (patience 5), with three seeds (42, 43, 44). Macro-F1
was chosen because it weights every question type equally, so a rare type cannot be hidden by a frequent one.

**Why these architectures.** Classification and comparison need *understanding*, not generation, so encoders are the
right family: they read the whole input in both directions at once (Devlin et al., 2019). DistilBERT is a smaller, distilled version
of BERT that fits a laptop; bge-small is built for retrieval and is small and fast. For NLI a **cross-encoder** reads
premise and hypothesis together, so attention can compare them word by word, which is more accurate for judging a
pair; a **bi-encoder** such as bge encodes each text separately, which is fast for searching thousands of passages
(Reimers & Gurevych, 2019).
A **decoder** (Qwen3) is used only where text must be written. FinBERT was considered and rejected: it is an encoder
fine-tuned for financial sentiment, so it can neither generate answers nor judge entailment.

### 4.4 Multi-step retrieval (requirement D)

Complex questions are decomposed by rules into sub-questions per company, period or comparison side (e.g. "Compare
NVIDIA's and AMD's revenue…" → one sub-question per company). Each sub-question is searched with the router and the
facts lookup; the results are interleaved, duplicates removed, and every chunk records which sub-question found it.
Rules were chosen over an LLM planner because they are deterministic, testable and need no extra LLM call per
sub-question on a laptop. The decomposition is used in the verifier's retry round (Section 4.6) and shown in the
app's "Multi-step trace". Whether answers really depend on combined evidence was tested directly (Section 7.4).

### 4.5 Answer generation

The top 8 chunks from the router and any XBRL fact lines are numbered E1…En, each with company, form, period,
section/page and accession. A local model (`qwen3:4b` via Ollama; Qwen Team, 2025; thinking mode off, temperature 0, seed 42, context
8,192 tokens) must return JSON that follows a schema: a short answer, a list of claims (text, type *fact* or
*inference*, cited E-ids), missing information and an abstain flag. A fact must be stated in one cited passage; an
inference combines or calculates from several. Code, not the LLM, then checks the output: invalid JSON is retried
once, unknown E-ids are removed, and uncited claims are flagged. The final answer text is built **only from supported
claims**; the model's own summary is kept as `draft_answer`.

The context length is set explicitly because Ollama's default silently truncates long prompts (measured in
Section 8). The seed was added after it turned out that temperature 0 alone did not give identical runs (Section 14).

### 4.6 Contradiction and evidence intelligence (requirement E)

Contradiction detection is not semantic similarity: two statements about the same company and metric are almost
always very similar, whether they conflict or not. The module therefore asks *why* two values differ, with rules in a
fixed order (the first that applies wins):

1. **entity** — different companies;
2. **period** — different reporting periods;
3. **scope** — segment or region vs consolidated total, or two different parts;
4. **rounding** — the same value written with different precision (difference ≤ 0.5%);
5. **recast** — a later filing restates the value (detected from recast wording and the XBRL history);
6. otherwise the NLI cross-encoder (trained on SNLI and MultiNLI according to its model card; Bowman et al., 2015;
   Williams et al., 2018) decides **genuine** (contradiction) or **none**.

Terminology (same metric under a different name or basis, values differing beyond rounding) is a step in version 2;
version 1 is the official one (Section 6.4). A numeric layer on the XBRL facts finds restatement candidates across
filings. In an answer, conflicts are computed by this module, not by the LLM, for evidence pairs of the same company
and metric (at least one of them cited). Genuine conflicts and "explained differences" (with their label) are shown
in separate sections, next to supported facts, supported inferences, uncertain claims, rejected claims and missing
information. Every factual claim carries its source references.

### 4.7 Self-evaluating response generation (requirement F)

The verifier checks each claim against **only its cited evidence**, without an LLM:

- **Numbers:** every amount in the claim must appear in the cited text within 0.5% (a percentage only matches a
  percentage; a bare table number is read as-is or in millions). An inference may also be a ratio, difference or
  percent change of two cited amounts (within 1%).
- **Period:** every period the claim names ("fiscal 2025", "Q3 2026") must appear in the cited text, or its fiscal
  end date (from the company's fiscal calendar) must be within 20 days of a cited item's period end.
- **Company:** every company the claim names must be the company of at least one cited item.
- **NLI:** the cited texts are split into lines; the maximum entailment over all lines is recorded, and contradiction
  is scored only on lines that contain one of the claim's numbers (otherwise the lines naming its metric or company).

A claim is **unsupported** if any check fails or contradiction ≥ 0.5; **supported** if nothing fails and either a
number matched or entailment ≥ 0.5; otherwise **uncertain**. At answer level the verifier checks **coverage**: every
company named in the question must have a supported claim, and a comparison question needs a supported inference. A
gap triggers **one retry** (one extra retrieval per missing company, a new generation, a new verification). If no
supported claim remains, or the model abstained, the system **abstains**; if some claims were rejected, the answer is
**partial**; otherwise it is **accepted**.

This check is independent of the generator: it uses exact number matching, the fiscal calendar and an NLI encoder, so
a wrong answer cannot argue its way past it. The thresholds were fixed before the evaluation. Three development fixes
were made on three development questions (not test questions): contradiction is scored only on lines that hold the
claim's numbers (unrelated lines had rejected correct claims), a percentage is never an amount, and the answer text is
built from supported claims. The verifier was then frozen and evaluated separately (Section 6.5).

### 4.8 Operational and evaluation decisions (D33–D38)

Six decisions concern how the system is run, demonstrated and evaluated rather than a single component. Their
reasons were recorded after the fact and are marked as such in `docs/decisions.md`.

| # | Decision | Reason | Evidence |
|---|---|---|---|
| D33 | Conflicts shown in an answer are computed by the contradiction module (v1), not listed by the LLM; only same-company, same-metric pairs with at least one cited item | the 4B model is not reliable at judging conflicts, while the module was evaluated separately; uncited comparisons would add noise | §6.4 (0.935 vs NLI alone 0.261) |
| D34 | Ollama runs with one request slot, one loaded model and a one-hour keep-alive | with the defaults Ollama used about 12.5 GB of RAM and a run crashed; the system answers one question at a time; keep-alive avoids a reload of about a minute during the demo | `qwen3:4b` 3.9 GB, 100% GPU after the change |
| D35 | The app uses the evaluated configuration (frozen router + TF-IDF + facts, contradiction v1), not the better-scoring post-hoc versions | the demo must match the reported results; the post-hoc scores come from the test data that revealed the bugs | tag `v1.0-evaluated`; both versions in §6.1 and §6.4 |
| D36 | Unverified relevance judgments are kept, and retrieval is also reported with verified judgments only, as lower and upper bounds | set 1 does not change, set 2 drops by at most 0.08 Recall@10, and the methods drop alike, so the comparison holds | §6.1 |
| D37 | Answers are labelled against what the question asks; a wrong period, stale number or wrong metric is incorrect; in doubt, the stricter label | consistent labels and a notion of "correct" tied to the question, not to the wording of the reference answer | §6.6 (agreement with the automatic score 24/33) |
| D38 | The evaluated system is frozen as tag `v1.0-evaluated`; after a code audit only demo-breaking and data-safety issues were fixed, refactors of evaluated code were skipped | every reported number must trace to a named version (see Section 5.5 for what can be re-run identically) | retrieval and contradiction outputs identical after the fixes; 120 tests; live app test 15/15 |

---

## 5. Evaluation design

### 5.1 Test questions

50 distinct questions of seven types: exact 7, semantic 8, temporal 8, relational 7, multi_hop 9, contradiction 6,
unanswerable 5. Each has a reference answer; 48 have gold evidence passages (accession, section/page, quote) and are
used for the retrieval metrics.

### 5.2 How the ground truth was made and verified

- **Drafting by AI.** All questions, reference answers and evidence quotes were drafted by AI, not written by the
  author. Set 1 (q01–q16, mq01–mq04, q21–q25) was drafted in a separate session; set 2 (q26–q50) was drafted after the router was frozen,
  from plain-text search of the corpus without the system's retrieval, with the training questions' source chunks
  excluded, and leak-checked against set 1 and the training questions (0 problems). Set-2 numbers were cross-checked
  against the XBRL facts.
- **Automatic check.** Every evidence quote was found in a stored chunk of the document it names.
- **Human verification.** The author checked every reference answer against the filings (set 1 on 11 Dec, set 2 on
  12 Dec). There was **no second human checker**.
- **Pooled relevance judgments.** Besides the gold evidence, other passages may also answer a question. The top
  results of every method were pooled and judged (225 rows). The judgments were drafted by AI; **136 were verified by
  the author**, 89 were not (Section 6.1 reports both).
- **Separation (EV4).** The evaluation questions were never used to train or tune a component. Two exceptions are
  stated openly: the router rules and the stop-word setting were designed with set 1 in view (in-sample), which is
  why set 2 exists. Training questions for the classifier come from separate, leak-checked data.

### 5.3 Metrics

Definitions follow standard information-retrieval practice (Manning et al., 2008).

| Metric | What it measures | Why here | Limitation |
|---|---|---|---|
| Recall@10 | share of questions with a relevant chunk in the top 10 | the generator sees about the top 8–10 | ignores the rank inside the top 10 |
| MRR | mean of 1 / rank of the first relevant chunk | rewards ranking the evidence first | only the first hit counts |
| EvR@10, Complete@10 | share of a question's evidence pieces found; share of questions with all pieces found | multi-evidence questions need every piece | depends on how pieces are defined |
| Strict vs lenient | gold chunk from the listed filing vs from any document of the company | identical text appears in several filings | lenient can credit the wrong year's copy |
| Macro-F1 | F1 per class, averaged equally | question types are imbalanced in importance | unstable on 25 test questions |
| Precision / recall / F1 (unsupported class) | how many flagged claims are really unsupported; how many unsupported claims are caught | the verifier's job is to catch unsupported claims | small samples; depends on the positive class |
| Human answer labels | correct, partial, incorrect, correct abstain, wrong abstain, should have abstained; accuracy with partial = 0.5 | the most reliable judgement of answer quality | one rater |
| Automatic key-number score | share of the reference answer's key numbers found in the answer (0.5%) | scales to the many optimisation variants | covers 28 of 45 answerable questions; punishes rounding and omitted context values |
| Latency, tokens, memory | median and p90 seconds; prompt tokens; tokens/s; RAM/VRAM | the hardware is limited | single machine |

nDCG was not used: the relevance judgments are binary, and only the first few passages matter for the generator.

### 5.4 Baselines

| Component | Baseline(s) |
|---|---|
| Retrieval | BM25 alone, dense alone, equal-weight RRF |
| Question-type classifier | TF-IDF + logistic regression |
| Contradiction | NLI alone; cosine similarity ≥ 0.9 |
| Verifier | citation present; NLI alone; **LLM self-check** (the same model asked whether the claim is supported) |
| Answers | **basic RAG**: same generator and prompt, dense top 8, no router, no facts lookup, no verifier, no retry |

### 5.5 Reproducibility setup

Fixed seeds (42; classifiers also 43 and 44), pinned packages, the model id (`qwen3:4b`, 359d7dd4bcda) and the Ollama
version are recorded. Tag `v1.0-evaluated` (commit 5e439cf) marks the evaluated system. The answer-level runs were made on 12 Dec with the
same configuration and generator/verifier logic, before the tag was set; the tag adds only the code-audit fixes, after
which the retrieval and contradiction outputs were re-run and found identical. The answer runs themselves cannot be
re-run identically under the later Ollama version (Section 14).
Variants (router versions, contradiction v2, optimisation settings) were run through command-line options or on
copies of the data, never by changing the official configuration.

---

## 6. Results and baseline comparisons

All numbers are in `docs/results_summary.md`, with their source files. Small samples matter: one question is worth
0.042 (24 questions), 0.021 (48), 0.022 (45) or 0.036 (28).

### 6.1 Retrieval

**Strict Recall@10 / MRR, with the pooled judgments:**

| Method | Set 1 (in-sample for the router) | Set 2 (held out) | All 48 |
|---|---|---|---|
| BM25, stop words removed | 0.375 / 0.245 | 0.375 / 0.281 | 0.375 / 0.263 |
| Dense (bge-small) | 0.625 / 0.399 | 0.542 / 0.298 | 0.583 / 0.348 |
| RRF (equal weights) | 0.583 / 0.400 | 0.458 / 0.276 | 0.521 / 0.338 |
| Router, frozen rules (as designed) | 0.667 / 0.437 | **0.542 / 0.325** | 0.604 / 0.381 |
| Router + TF-IDF classifier + facts lookup (system) **[post-hoc: added after set 2 was seen]** | 0.750 / 0.492 | 0.708 / 0.483 | **0.729 / 0.487** |

- **Set 1 vs set 2.** The rule-based router's advantage on set 1 was partly in-sample: on the held-out set 2 it
  matches dense retrieval on recall (0.542) and is better on MRR and on Complete@10 (0.458 vs 0.333 for dense).
- **The XBRL facts lookup** is the largest single gain: strict Recall@10 over all 48 questions rises from 0.625 to
  0.729 and MRR from 0.411 to 0.487. It finds evidence for six number questions that text search missed, but lowers
  the rank on four others (q03, q16, q22, q43). The classifier choice and the facts lookup were added after set 2
  was seen, so these numbers are post-hoc; the facts alias table was not tuned on the questions.
- **BM25 alone is the weakest method** but keeps exact-term questions strong (exact questions: 1.00 Recall@10 on
  set 1 with stop-word removal).
- **By question type (B4).** Strict scores over the 48 questions with evidence, Recall@10 / MRR / Complete@10:

  | Type | n | Router, frozen rules | System router (frozen rules + TF-IDF + facts) |
  |---|---|---|---|
  | exact | 7 | 0.714 / 0.571 / 0.714 | 0.714 / 0.444 / 0.714 |
  | semantic | 8 | 0.750 / 0.343 / 0.750 | 0.750 / 0.343 / 0.750 |
  | temporal | 8 | 0.625 / 0.354 / 0.625 | **0.875 / 0.674 / 0.875** |
  | relational | 7 | 0.857 / 0.857 / 0.714 | 0.857 / 0.786 / 0.714 |
  | multi_hop | 9 | 0.222 / 0.167 / 0.111 | 0.556 / 0.368 / 0.222 |
  | contradiction | 6 | 0.833 / 0.204 / 0.500 | 1.000 / 0.556 / 0.333 |

  Exact-terminology, semantic and relationship questions are retrieved well by both versions. The facts lookup
  lifts temporal questions from 0.625 to 0.875 Recall@10 and helps multi-hop, but lowers the rank on exact questions
  (MRR 0.571 → 0.444). Multi-hop remains the weakest type: only 2 of 9 questions have all their evidence in the top 10.
- **Unverified judgments.** Using only the author-verified judgments, set 1 does not change, and set 2 drops by up to
  0.08 Recall@10 (strict). The true set-2 score therefore lies between the verified-only and the official figure,
  e.g. 0.500–0.542 for the frozen router. The ranking of the methods is similar under both.

### 6.2 Question-type classifier (fine-tuned transformer vs baseline)

| Model (mean ± sd, 3 seeds) | Validation macro-F1 | Test accuracy | Test macro-F1 |
|---|---|---|---|
| **TF-IDF + logistic regression** | 0.767 | **0.800** | **0.797** |
| DistilBERT, fine-tuned | 0.868 ± 0.011 | 0.547 ± 0.046 | 0.550 ± 0.048 |
| bge-small, fine-tuned | **0.908 ± 0.018** | 0.533 ± 0.046 | 0.547 ± 0.039 |

The fine-tuned encoders win clearly on validation and lose clearly on the 25 test questions. The gap is far larger
than the variation between seeds. The likely cause is **distribution shift**: training and validation questions were
AI-written in one style, so the encoders learned the style as well as the meaning, and the validation set, drawn from
the same style, could not reveal it. TF-IDF relies on style-independent keywords ("compare", "latest", a year). The
encoders called most temporal test questions *multi_hop* (0–1 of 4 right; TF-IDF 4 of 4). The router uses TF-IDF;
this choice was made after seeing the test result and is stated as post-hoc. The fine-tuned model remains selectable.

### 6.3 Document processing components

| Component | Result |
|---|---|
| Near-duplicates | 9 document pairs (each 10-K with its PDF version for 4 companies, the AMD 10-K vs 10-K/A, consecutive 10-Qs) and 1,021 chunk pairs; MinHash estimate vs exact Jaccard: mean error 0.033 on 200 pairs; Apple 10-K HTML vs PDF detected by containment 0.85 although Jaccard is only 0.52 |
| Planted near-copies (5% of words changed) | LSH candidates 49/50, but 0/50 above the 0.8 threshold: the edits lowered Jaccard to about 0.63 |
| Document classifier, leave-one-company-out | document accuracy 0.737 (42/57), chunk accuracy 0.490; press releases 19/20; errors mostly 10-Q → 10-K (7) and 10-K ↔ annual report |
| Entities | 116,254 (ORG 37,405, DATE 34,678, MONEY 22,281, GPE 10,938, PERCENT 8,918, PRODUCT 2,034); NER itself not evaluated |
| Relations | 1,911; **precision 7/40 = 0.175** on a random sample labelled by the author |
| Incremental upload | searchable after a 0.03 s index update; removal in 0.19 s |

Because of the low relation precision, extracted relations are **not used as facts in answers**; numbers come from
XBRL. They serve for browsing only.

### 6.4 Contradiction detection

46 pairs: 38 real (all verified by the author) and 8 synthetic.

| Method | All | Real | Synthetic | Genuine precision | Genuine recall |
|---|---|---|---|---|---|
| **Module v1 (official)** | **0.935** | 0.921 | 1.000 | 0.900 | 1.000 |
| Module v2 (+ terminology step, post-hoc) | 0.957 | 0.947 | 1.000 | 0.900 | 1.000 |
| NLI alone | 0.261 | 0.105 | 1.000 | 0.310 | 1.000 |
| Cosine similarity ≥ 0.9 | 0.152 | 0.053 | 0.625 | 0.600 | 0.667 |

NLI alone finds every real conflict but calls almost every period, entity, scope or rounding difference a
contradiction (precision 0.310): without the rules it labels 8 of 9 period pairs and 4 of 5 entity pairs "genuine".
Similarity cannot tell "same topic" from "conflicting facts". The rules remove the false alarms while keeping recall
at 1.0. **Label correction:** after the first evaluation, the written definition of *terminology* turned out to include
different metrics. It was narrowed, and one pair (c26, operating income vs net income) changed from terminology to
none. Before the correction v1 scored 0.913; both values are reported.

### 6.5 Verifier

60 claims: 30 real claims from generated answers (sampled 10 per verifier verdict, labelled by the author without
seeing the verdict) and 30 planted errors (10 numbers × 1.15, 10 company swaps, 10 years ± 1). Positive class =
unsupported; "uncertain" counts as flagged (decided before the results).

| Method | P | R | F1 | Real claims: accuracy | Time per claim |
|---|---|---|---|---|---|
| **Verifier (official)** | 0.72 | **0.79** | 0.76 | **0.57** | 0.05 s |
| NLI alone (entailment < 0.5) | 0.69 | 0.90 | 0.78 | 0.43 | 0.05 s |
| **LLM self-check** (qwen3:4b) | 1.00 | **0.15** | 0.27 | 0.70* | 2.81 s |
| Citation present | – | 0.00 | 0.00 | 0.70* | 0.00 s |

\* These methods flag (almost) nothing, so their real-claim accuracy equals the share of supported claims in the sample.

- **Asking the LLM does not work:** it accepts almost every claim, missing 24 of the 30 planted errors, and it is
  about 50 times slower. This is the measured reason why the brief calls an LLM self-check insufficient.
- **The verifier is about as good as NLI alone at detection** (F1 0.76 vs 0.78), but it raises fewer false alarms on
  real claims (accuracy 0.57 vs 0.43), its "supported" verdicts were right 9 times out of 10, and it gives a reason
  for every rejection (number, period, company or NLI).
- On planted errors the verifier caught all company swaps (10/10) but only 6/10 number changes and 7/10 year
  changes (cause in Section 9.2).
- Sensitivity (secondary, post-hoc): counting "uncertain" as supported raises F1 to 0.81.

### 6.6 Answer quality

**Human labels on the official run** (45 answerable + 5 unanswerable questions):

| Type | n | Correct / partial / incorrect | Accuracy | When answered | Coverage |
|---|---|---|---|---|---|
| exact | 7 | 3 / 0 / 2 | 0.43 | 0.60 | 5/7 |
| semantic | 8 | 3 / 0 / 4 | 0.38 | 0.43 | 7/8 |
| temporal | 8 | 6 / 0 / 1 | **0.75** | 0.86 | 7/8 |
| relational | 7 | 1 / 3 / 0 | 0.36 | 0.62 | 4/7 |
| multi_hop | 9 | 0 / 0 / 7 | **0.00** | 0.00 | 7/9 |
| contradiction | 6 | 2 / 2 / 1 | 0.50 | 0.60 | 5/6 |
| **answerable, all** | 45 | 15 / 5 / 15 | **0.39** | **0.50** | 35/45 |
| unanswerable | 5 | abstained correctly 5/5 | 1.00 | – | – |

The system never answered a question it should have refused. It abstained wrongly on 10 answerable questions.

**Comparison with basic RAG** (automatic key-number score, 28 scorable questions):

| | Basic RAG | Pipeline, before verifier | Pipeline, final |
|---|---|---|---|
| Key-number score (answerable) | 0.34 | **0.48** | 0.47 |
| Temporal | 0.31 | 0.42 | **0.56** |
| Multi-hop | 0.18 | 0.32 | 0.30 |
| Unanswerable: abstained | 3/5 | 3/5 | **5/5** |
| Abstained on answerable | 2/45 | 1/45 | 10/45 |
| Score on answered questions only | 0.35 | 0.48 | **0.55** |

The router, period filters, TF-IDF classifier and facts lookup (the last two added post-hoc) lift the score from 0.34 to 0.48, mainly on temporal and multi-hop
questions. The verifier does not raise the overall score; it makes the system **more cautious**: it adds correct
abstentions (5/5 instead of 3/5) and a higher score on the questions it does answer, at the cost of 9 more wrong
abstentions.

**Validity of the automatic score.** On the 33 questions with both, it agrees exactly with the human labels on 24.
It is reliable at the extremes (score 0 → human "incorrect" 10/10; score 1 → human "correct" 12/13) and misleading in
between, partly because it also counts context values in the reference answer that the question did not ask for.
The human labels are the main result; the automatic score is used for trends and for the optimisation variants.

### 6.7 Runtime

| Step | Time |
|---|---|
| Answer (official run) | median 8.7 s, p90 12.8 s; generation median 6.1 s |
| Verifier per answer | median 0.12 s |
| Retrieval per question | BM25 2.5–8.7 ms; dense 11–14 ms; router + facts 19 ms |
| Dense encoding of all chunks | 78 s on the GPU vs 528 s on the CPU (identical rankings) |
| MinHash full run / incremental | 66 s / 2.3 s |
| App startup | 14–20 s; warm-up 5.9 s; memory 5.2 GB RAM + 3.9 GB VRAM for the model |

---

## 7. Ablation studies

### 7.1 Multi-step decomposition (retrieval)

| Strict R@10 / MRR, all 48 | Without | With decomposition |
|---|---|---|
| Router + TF-IDF + facts | 0.729 / 0.487 | 0.708 / 0.483 |

Complete@10 is unchanged for multi_hop (0.222), relational (0.714) and contradiction (0.333). Only 3 of 11 split
questions change, all for the worse; q32 loses its evidence through a false split on the word "than". Where the split
was correct, the router with the facts lookup had already found both sides.

### 7.2 Retry round (seeded runs)

| | No retry | With retry |
|---|---|---|
| Accept / partial / abstain | 14 / 19 / 17 | 16 / 19 / 15 |
| Wrong abstentions | 12/45 | 10/45 |

The 34 questions that never retried are identical in both runs. Of the 16 retried questions, the retry helped 4 and
hurt 2 (mq01 and q41 went from partial to abstain), because the second answer replaces the first.

### 7.3 Draft vs final answer (verifier effect within one run)

Section 6.6 compares the model's draft with the final, verified answer of the same run: same overall score
(0.48 vs 0.47), correct abstentions 3/5 → 5/5, wrong abstentions 1/45 → 10/45. This is not a clean "verifier off"
ablation: on the 16 questions that went through the retry, the draft is the post-retry draft, and the retry was
triggered by the verifier, so the draft column already contains part of the verifier's effect on those questions.

### 7.4 Evidence dependency (requirement D)

To show that answers depend on combined evidence, each answer whose supported claims cite at least two documents
(18 of 50) was regenerated and re-verified on its saved evidence with **one document removed at a time**, compared
with a control run on the full evidence (68 runs, on Ollama 0.40.22). Four controls differed from run1 (q04, q16,
q21, q33) because the newer Ollama version is not deterministic; each removal is therefore compared with its own
control, not with run1, and the conclusions are drawn from that comparison.

- By the criterion fixed before the run (every removal loses a supported claim, the comparison, coverage, or leads to
  abstention), **5 of 18** answers depend on the combination.
- *Example q16 (NVIDIA vs AMD revenue):* without NVIDIA's 10-Q the verifier reports "no supported claim for NVDA, no
  supported comparison"; without AMD's 10-Q the model abstains. Only the pair answers the question.
- *Example q40 (Microsoft buybacks):* the answer needs the quarterly XBRL fact and the fiscal-year fact; removing
  either leaves no supported comparison.
- **Why most answers survive a removal:** the same facts are filed several times — a 10-K and its PDF copy, risk
  factors repeated across filings, a 10-Q that already contains the press release's numbers. These are exactly the
  near-duplicates that MinHash finds.
- A reading of the claims made during the AI-assisted analysis suggested 6 of 18 rather than 5, because the automatic
  criterion counts claims: it misreads duplicated sentences as dependency and misses comparisons that become wrong.
  This reading was not independently checked by the author; the official figure is 5 of 18.

---

## 8. Resource-constrained optimisation (requirement G) and final configuration

Each factor was varied alone, with seed 42, on copies of the data. After an automatic Ollama update the generator was
no longer fully reproducible (Section 14), so the generation variants are compared with the range of three baseline
runs: key-number score **0.438–0.468**, wrong abstentions 9–11.

| Factor | Settings | Result | Chosen |
|---|---|---|---|
| Chunk size | 150/30, **250/50**, 400/80 | 150 worse for every method (router lenient R@10 0.667); 400 helps BM25 clearly (R@10 0.396 → 0.521, about 6 questions) and the router by one question (0.771 → 0.792), but 54.6% of its chunks exceed bge's 512-token limit and dense drops (0.542 vs 0.625) | 250/50 |
| Embedding model | **bge-small**, bge-base, all-MiniLM-L6-v2 | bge-base: +2 questions for dense alone, no gain in the router, 2.6× slower to encode, twice the index size; MiniLM truncates 99.6% of chunks (256-token limit) and loses clearly | bge-small |
| Exact vs approximate index | **exact scan**, HNSW via faiss (Malkov & Yashunin, 2020; Johnson et al., 2021) (efSearch 64, 10) | exact 0.139 ms per query; HNSW-64 0.059 ms with top-10 overlap 0.994 and the same scores; HNSW-10 loses 4 questions for dense; the router is unaffected | exact |
| Retrieval depth | k = 4, **8**, 12 | k = 4: 0.355 (evidence missing); k = 12: 0.268, 15 wrong abstentions (more distractors, e.g. neighbouring periods) | k = 8 |
| Context length | 4,096, **8,192** | 4,096: 27 of 50 prompts are longer; Ollama silently cut 25 of them to 2,050 tokens, score 0.098, 31 wrong abstentions | 8,192 |
| Model size | qwen3 **1.7B**, **4B**, **8B** | 1.7B: 1.9× faster (148.6 vs 78 tokens/s), score 0.382, answered one unanswerable question; 8B: fits on the GPU (7.5 GB peak), slower (54.5 tokens/s), score 0.396 | 4B |
| Generation latency | per run | official median 8.7 s / p90 12.8 s; 1.7B 5.4 / 10.6 s; 8B 8.0 / 17.3 s; k = 12 p90 23.8 s; num_ctx 4096 p90 244 s (timeouts) | — |

**Final configuration — the best trade-off, not the best value on every metric:** chunks 250/50, bge-small with exact
search, top 8 chunks, context 8,192, qwen3:4b. 400-word chunks raise the router by one question but break dense
retrieval (over half the chunks exceed the encoder's limit); bge-base helps dense retrieval alone but gives no router
gain at 2.6× the encoding cost; exact search is as good as HNSW and fast enough at this size; k = 8, the 8,192 context
and the 4B model were best on the answer score within the noise band. BM25 (k₁ 1.5, b 0.75) and RRF (k 60) use the standard values,
and the verifier thresholds were fixed before the evaluation; tuning them now would mean tuning on the test set. The
system uses the evaluated router (frozen rules + TF-IDF + facts) and contradiction v1; the post-hoc improvements are
selectable but not used, so the demo matches the reported results.

---

## 9. Failure analysis

The full analysis is in `docs/failure_analysis.md` (13 sections). The main failures and their causes:

### 9.1 Answer errors

| Cause | n | Example |
|---|---|---|
| Wrong abstention | 10 | q47: the draft was correct ("$3.3 billion … $3,320 million"), but the verifier rejected it and the system abstained |
| Wrong period | 5 | q40: Microsoft's full-year buybacks ($22,271M) given as the "average quarter" (≈ $5,568M) |
| Incomplete / does not answer | 5 | q46: says a figure changed but not why (the $4,720M reclassification is missing) |
| Wrong company or metric | 3 | q43: Intel's restructuring charge taken from a cash-flow line (3,969) instead of the note (4,294) |
| Stale number | 2 | q02: 36,000 employees from the FY2025 10-K instead of 42,000 in the FY2026 10-K |

In 9 of the 10 wrong abstentions the abstention comes from the verifier, not the model; in four the draft was correct.
Wrong periods arise because filing tables put several periods side by side and the verifier does not tie a number to
its column. Stale numbers arise because two years of 10-Ks contain nearly the same sections and nothing prefers the
newest. Multi-hop questions fail mostly through these period errors.

### 9.2 Verifier misses

All 8 missed unsupported claims passed with "numbers found in the cited evidence". The root cause: **values are
matched "somewhere"**. A number may match any number in any cited text and a period any year in it; they need not be
in the same row, column or metric. Examples: a planted "22% increase" matched "decreased 22%" of another product line;
a planted fiscal-2025 value matched the fiscal-2026 column of the same row (0.05% apart). Further causes: form names
such as "10-Q" are read as the number 10; NLI reads only the first 48 lines of the cited texts (21 of the 60 claims
cite more); labels such as "average quarter" or "whole year" are never checked; and a fixed 0.5% tolerance is too
strict for rounded numbers ("$3.3 billion" vs 3,320) and too loose for neighbouring columns.

### 9.3 Contradiction errors

- c33: "609" has no "$" and no thousands comma, so it is not read as an amount; the module also reads the first table
  column, which here is the wrong year.
- c45: Gaming renamed Xbox; the first-column rule compares two different quarters.
- A false conflict in the app: two table rows with identical SG&A values, one with an extra percentage column, fall
  through to NLI, which gives contradiction 0.77 in one direction and entailment 0.72 in the other. NLI is not
  symmetric and is unreliable on table rows. The same pattern (pair c35) was handled correctly.

### 9.4 Relations

Precision 0.175: table text without "|" read as sentences, bullet fragments tagged as organisations, loose triggers,
and changes read as totals ("revenue decreased $597 million" → revenue = $597M).

### 9.5 Retrieval and multi-step

The decomposition gave no gain; the word "than" was split as a comparison where none existed (q32).

### 9.6 Silent truncation and the warning flaw

With a 4,096-token context Ollama cut prompts without error. The generator's warning ("prompt may be truncated")
fired only twice, because Ollama reports the token count after cutting.


### 9.7 Question-type classifier

The fine-tuned encoders won on validation and lost on the test questions (Section 6.2): the AI-written training and
validation questions share one style, so validation could not reveal the distribution shift. Fix: train or at least
validate on human-written questions.

### 9.8 Further retrieval failures

- **In-sample router rules.** Strict Recall@10 0.667 on set 1 (rules written while reading it) vs 0.542 on the
  held-out set 2.
- **Three router bugs found on set 2**, still present in the frozen router that the app uses: "latest 10-K" received
  the latest-10-Q filter (q26), "which companies" removed the named company (q38), and product names such as "iPhone"
  are not mapped to a company (q41). They are fixed only in the post-hoc "fixed" version.
- **Equal-weight RRF** let BM25's wrong hits push dense's correct ones out of the top 10 (q08, q15, q22).
- **The facts lookup lowers some ranks** (q03 from rank 1 to 9; q16, q22, q43) because its chunks take top slots, and
  it maps "restructuring" to the first matching XBRL concept (Intel: 3,969 instead of the note total 4,294).
- **Extraction limits:** Intel's filings have no Item headings in the body (95% of its 10-K chunks have no section),
  743 of 1,484 table-heavy chunks start mid-table, and 56 chunks exceed bge's 512-token limit.

### 9.9 Document processing

The document classifier confuses 10-Q, 10-K and annual report (7 of 20 10-Qs predicted as 10-K) because they contain
the same statements; "other" is never predicted; the stored classes of corpus documents come from a model trained on
them, so only uploads get an unseen prediction. MinHash with 5-word shingles turns a 5% edit into Jaccard ≈ 0.63, so
lightly edited copies are candidates (49/50) but fall below the 0.8 threshold (0/50).

### 9.10 Generation

The model ignored an explicit rule about period names: on a development question it called NVIDIA's quarter ended
25 October 2026 (Q3 fiscal 2027) "Q3 2026"; the verifier rejected the claim for its period. Before the seed was
fixed, temperature 0 gave different answers on 11 of 37 comparable questions.

### 9.11 Application robustness

Live tests and a code audit before submission found the following; all were fixed, and the retrieval and
contradiction outputs stayed identical afterwards.

| Problem | Found by | Effect if not fixed |
|---|---|---|
| Upload form used a session key reserved by Streamlit | live upload test | every upload showed an error after the document was already stored |
| Warm-up loaded the model without the context setting | `ollama ps` (context 4,096) | the first real question reloaded the model |
| Ollama's default parallel slots used ~12.5 GB of RAM | out-of-memory crash of a run | the app could crash in the demo (now 3.9 GB, 100% GPU) |
| The upload's "period" field was not validated | code audit | one typo broke every later answer citing that document |
| Uploaded XBRL facts stayed in memory after removal | code audit | answers could cite removed numbers while the app reported the corpus as restored |
| An impossible date ("February 30") crashed the Ask and Compare tabs | code audit | a typo crashed the request |
| The upload flag was written in a second transaction | code audit | a failed upload could stay in the evaluation corpus unnoticed |
| Scripts could overwrite the frozen answer folder | code audit | the labelled verifier claims would lose their source answers |

### 9.12 Evaluation-process issues

These are failures of the evaluation process, not of the system. Each was found during the work and corrected or
reported:

- **Ground truth:** all questions and reference answers were drafted by AI and verified once by the author, with no
  second checker; one draft reference answer (q01) contained details not in its evidence and was corrected.
- **Unverified judgments:** 89 of 225 relevance judgments are unverified; retrieval is reported with bounds.
- **A label definition was too broad:** "terminology" first included different metrics; after evaluation it was
  narrowed and one pair (c26) relabelled; both scores are reported (0.913 and 0.935).
- **A hand edit corrupted a data column:** two real contradiction pairs were marked synthetic by a manual edit; found
  in a repository check and fixed, with identical results.
- **Documentation described a process that did not happen:** the evaluation README first described the questions as
  written by the author with a second check; it was corrected to the real process.
- **Early retrieval numbers are not reproducible:** they were measured before the relevance judgments existed and are
  not used as results.
- **Measurement blind spots:** the automatic answer score counts context values the question did not ask for and
  misses rounded numbers (24/33 agreement with human labels); the dependency criterion counts claims; the verifier
  sample is stratified by verdict.

---

## 10. Unexpected results

- **The fine-tuned transformers lost to TF-IDF** on the test questions despite winning on validation (distribution
  shift, Section 6.2).
- **The 8B model did not beat the 4B model.** In the three questions where all 4B runs scored 1 and 8B scored 0, one
  is a real 8B reasoning error (q45), one is 8B being too cautious (it abstained by itself and so never retried, q03),
  and one is a verifier false positive (q14: entailment 0.992 but contradiction 0.67 on unrelated lines that only name
  the company). This suggests that the system around the model — prompt and verifier developed with 4B outputs —
  contributes to the gap. With one 8B run and 28 scored questions this is suggestive, not proven.
- **The verifier is not better than NLI alone at detection**: a matched number overrules a low entailment score, and
  the number check is loose.
- **The retry hurt two answers**, because it replaces rather than merges.
- **Temperature 0 was not reproducible**, and after a software update a fixed seed was not either (Section 14).
- **The multi-step decomposition gave no retrieval gain**, although multi-hop is the weakest question type.

---

## 11. Limitations

- **Small samples:** 45 answerable questions, 60 verifier claims, 46 contradiction pairs and 40 relations; one item
  moves a rate by 2–4 points.
- **Ground truth:** all questions and reference answers were drafted by AI and verified by one person; 89 of 225
  relevance judgments are unverified (bounds reported).
- **In-sample and post-hoc results** are marked as such: the set-1 router scores, the stop-word setting, the TF-IDF
  choice, the facts lookup, the router fixes, contradiction v2 and the c26 label correction.
- **Verifier:** checks presence, not alignment, of number, metric and period; causes most wrong abstentions.
- **Multi-hop reasoning** across periods is not solved.
- **Minimal components:** NER, relations, document classification and decomposition are minimal versions; relations
  are not reliable enough to use as facts.
- **Tables:** column structure is lost; numbers are read from the first column.
- **Reproducibility** depends on the Ollama version.
- **Scope:** five large US technology companies, English only, one laptop.

---

## 12. Final recommendations

Ordered by expected impact, each based on a measured failure:

1. **Align number, metric and period in the verifier.** Check them on the same line or table row, read the period
   from the column header, and verify labels ("quarter", "fiscal year", "year to date") against the length of the
   evidence's period. This targets wrong periods, stale numbers and most verifier misses.
2. **Base the number tolerance on the precision of the written number** ("$3.3 billion" means 3.25–3.35 billion),
   instead of a fixed 0.5%. This reduces wrong abstentions and closes neighbouring-column matches.
3. **Treat uncertain non-numeric claims as hedged, not removed**, so that correct wordings do not cause abstention.
4. **Make the retry merge, not replace:** keep the supported claims of the first round, and never let a retry turn a
   partial answer into an abstention.
5. **Collapse near-duplicate evidence before generation**, using the existing MinHash pairs, to free evidence slots
   for genuinely different documents.
6. **Parse tables with their headers** in the contradiction module; skip NLI for equal values, and require agreement
   in both directions when NLI is used.
7. **Count prompt tokens before sending** and drop the lowest-ranked evidence until the prompt fits.
8. **Fine-tune the question classifier on human-written questions**, or at least validate on them.
9. **Pin and record the inference-server version** in every answer file.
10. **Split questions only when each part names its own company or period.**

---

## 13. Conclusions

The system meets every requirement of the brief with a working, evaluated implementation: three document formats with
classification, duplicate detection, entities, relations and incremental addition; three retrieval methods,
including BM25 written from scratch, combined by a router; three transformer tasks with a fine-tuned component and
baselines; multi-step retrieval with a demonstration that answers can depend on combined evidence; a contradiction
module that separates real conflicts from period, entity, scope, terminology, rounding and recast differences; an
independent verifier evaluated on its own; and measured optimisation of seven resource factors.

Four findings stand out. First, **structure beats plain retrieval for financial questions**: the router, period
filters and XBRL lookup raise the key-number score from 0.34 (basic RAG) to 0.48 and temporal retrieval from 0.625
to 0.875 (with retrieval additions — the facts lookup and the TF-IDF classifier — made after the held-out set was
seen, so these gains are partly post-hoc). Second, **contradiction detection needs reasoning about why values differ, not similarity**: ordered rules
plus NLI reach 0.935, against 0.261 for NLI alone and 0.152 for similarity. Third, **a generator cannot check
itself**: the LLM self-check caught 15% of unsupported claims, the rule-based verifier 79%. Fourth, **the verifier
makes the system safer but not more correct**: it abstains correctly on every unanswerable question, but it causes
most wrong abstentions and does not catch numbers taken from the wrong period.

The main weakness is reasoning across periods: multi-hop questions are not solved, and the most common answer error
is a correct number from the wrong column or year. The evaluation also showed how easily results can be optimistic:
rules written while reading the test questions, a validation set that shares the training data's style, a seed that
stops working after a software update, and evaluation data drafted by AI and checked by one person. These points are
reported with the results rather than hidden, and they lead directly to the recommendations in Section 12, of which
aligning number, metric and period in the verifier is the most important.

---

## 14. Reproducibility

- Python 3.11.9, pinned `requirements.txt`, CUDA build of torch; hardware RTX 5050 Laptop (8 GB), Ryzen 9 8940HX,
  15.2 GB RAM.
- Seeds 42 throughout; model `qwen3:4b` (id 359d7dd4bcda).
- **Generation determinism:** at temperature 0 without a seed, 11 of 37 comparable questions gave different answers
  between runs. With seed 42 on Ollama 0.40.21, two runs were identical on 50 of 50 questions; this run is the
  official one. After an automatic update to Ollama 0.40.22, reruns matched it on only 22 of 50 and differed from each
  other. Reproducibility therefore depends on the whole software stack, not only on the code and the seed.
- A fresh clone in a new environment installs from `requirements.txt`, passes the test suite (120 tests) and starts
  the app; the README lists every step, including the data download and the Ollama setup.

---

## 15. Use of generative AI

Generative AI was used throughout the project, as the brief allows. The full declaration is `docs/ai_usage_log.md`
(components, significant prompts, generated content, the author's changes, verification and corrections). This
section summarises who did what.

**What AI produced**

- **Code:** all code was AI-written from the author's task descriptions: the Day-1 code by Claude (chat), everything
  from 10 Dec 12:18 onwards by Claude Code.
- **Design proposals:** most technical design options (for example the verifier rules and thresholds, the router
  weights, the contradiction label order, the evaluation design) were proposed by Claude in a mentoring chat; the
  author chose between options or accepted a recommendation. Reasons that were not written down at the time are marked
  "recorded from memory" in `docs/decisions.md`.
- **Data drafts:** the 50 evaluation questions with reference answers and evidence, the pooled relevance judgments,
  the 420 training questions and all 46 contradiction pairs (the 38 real pairs as exact quotes from the filings, plus 8
  synthetic pairs) were drafted by AI.
- **This report** was drafted by Claude from the repository's result files.

**What the author did**

- **Decisions:** the domain and the constraints (no paid API, local hardware); keeping MinHash from scratch after
  considering a rollback; the scope label in the contradiction module; using the evaluated configuration in the app
  instead of the better-scoring post-hoc versions; keeping v1 as the official contradiction result and reporting both
  scores after the label correction; sorting the code-audit findings (six fixes kept, three refactors rejected).
- **Verification of AI-drafted data:** all 50 reference answers against the filings, all 38 real contradiction pairs,
  136 of 225 relevance judgments, and 70 training labels (agreement 92.9%, κ = 0.92).
- **Hand labelling:** 40 relations, 30 verifier claims (without seeing the verdict) and the answers to all 50
  questions.
- **Running and checking:** running the scripts and the app, reviewing outputs, deciding what to commit, and pushing.

**Corrections of AI output** (details in the log): PDF sources that were too old (FinanceBench; Islam et al., 2023), a gold answer with
details not in its evidence (q01), a label definition that was too broad (terminology), an inaccurate description of
the evaluation process in the documentation, a mislabelled data column, and several code bugs found by tests and the
audit.

**Limits of this process.** The evaluation data was drafted by AI and verified by one person; part of the code was
reviewed through its tests and outputs rather than line by line. The safeguards were a held-out question set written
after the router was frozen, leak checks, automatic quote checks, reporting unverified judgments as bounds, and
marking post-hoc results.

---

## References

- Robertson, S., & Zaragoza, H. (2009). The probabilistic relevance framework: BM25 and beyond. *Foundations and
  Trends in Information Retrieval*, 3(4), 333–389.
- Manning, C. D., Raghavan, P., & Schütze, H. (2008). *Introduction to Information Retrieval*. Cambridge University
  Press.
- Bird, S., Klein, E., & Loper, E. (2009). *Natural Language Processing with Python*. O'Reilly Media. (NLTK)
- Pedregosa, F., et al. (2011). Scikit-learn: Machine learning in Python. *Journal of Machine Learning Research*, 12,
  2825–2830.
- Broder, A. Z. (1997). On the resemblance and containment of documents. *Proceedings of Compression and Complexity
  of Sequences 1997*, 21–29.
- Leskovec, J., Rajaraman, A., & Ullman, J. D. (2014). *Mining of Massive Datasets* (2nd ed.), Chapter 3: Finding
  similar items. Cambridge University Press.
- Cormack, G. V., Clarke, C. L. A., & Büttcher, S. (2009). Reciprocal rank fusion outperforms Condorcet and
  individual rank learning methods. *Proceedings of SIGIR 2009*, 758–759.
- Lewis, P., et al. (2020). Retrieval-augmented generation for knowledge-intensive NLP tasks. *Advances in Neural
  Information Processing Systems 33*.
- Devlin, J., Chang, M.-W., Lee, K., & Toutanova, K. (2019). BERT: Pre-training of deep bidirectional transformers for
  language understanding. *Proceedings of NAACL-HLT 2019*.
- Sanh, V., Debut, L., Chaumond, J., & Wolf, T. (2019). DistilBERT, a distilled version of BERT: smaller, faster,
  cheaper and lighter. arXiv:1910.01108.
- Reimers, N., & Gurevych, I. (2019). Sentence-BERT: Sentence embeddings using Siamese BERT-networks. *Proceedings of
  EMNLP-IJCNLP 2019*.
- Xiao, S., Liu, Z., Zhang, P., & Muennighoff, N. (2023). C-Pack: Packaged resources to advance general Chinese
  embedding. arXiv:2309.07597. (BGE models)
- He, P., Gao, J., & Chen, W. (2023). DeBERTaV3: Improving DeBERTa using ELECTRA-style pre-training with
  gradient-disentangled embedding sharing. *ICLR 2023*. arXiv:2111.09543.
- Bowman, S. R., Angeli, G., Potts, C., & Manning, C. D. (2015). A large annotated corpus for learning natural language
  inference. *Proceedings of EMNLP 2015*.
- Williams, A., Nangia, N., & Bowman, S. R. (2018). A broad-coverage challenge corpus for sentence understanding
  through inference. *Proceedings of NAACL-HLT 2018*.
- Qwen Team (2025). Qwen3 technical report. arXiv:2505.09388.
- Honnibal, M., Montani, I., Van Landeghem, S., & Boyd, A. (2020). spaCy: Industrial-strength natural language
  processing in Python. Zenodo. doi:10.5281/zenodo.1212303.
- Malkov, Y. A., & Yashunin, D. A. (2020). Efficient and robust approximate nearest neighbor search using hierarchical
  navigable small world graphs. *IEEE Transactions on Pattern Analysis and Machine Intelligence*, 42(4), 824–836.
- Johnson, J., Douze, M., & Jégou, H. (2021). Billion-scale similarity search with GPUs. *IEEE Transactions on Big
  Data*, 7(3), 535–547. (faiss)
- Cohen, J. (1960). A coefficient of agreement for nominal scales. *Educational and Psychological Measurement*, 20(1),
  37–46.
- Islam, P., Kannappan, A., Kiela, D., Qian, R., Scherrer, N., & Vidgen, B. (2023). FinanceBench: A new benchmark for
  financial question answering. arXiv:2311.11944. (considered as a data source, not used)
- U.S. Securities and Exchange Commission. (n.d.). EDGAR application programming interfaces (data.sec.gov) and fair access
  policy. https://www.sec.gov/search-filings/edgar-application-programming-interfaces
- Model cards: `BAAI/bge-small-en-v1.5`, `cross-encoder/nli-deberta-v3-small`, `distilbert-base-uncased`, Hugging Face.

---

## Appendix A. Requirement traceability

| Requirement | Implementation | Evidence |
|---|---|---|
| A1 three formats | HTML, PDF, XBRL JSON loaders | §2.1; 62 documents |
| A2 classification | TF-IDF + LR, majority vote | §6.3: 0.737 |
| A3 duplicates | SHA-256; MinHash + LSH from scratch | §4.1, §6.3 |
| A4 NER | spaCy `en_core_web_sm` | §6.3 |
| A5 relations | sentence patterns | §6.3: precision 0.175 |
| A6 metadata | SQLite store | §4.1 |
| A7 incremental | per-document ingestion; BM25/dense add and remove | §4.1; 0.03 s |
| A8 preprocessing justified | tables as rows, PDF fixes, chunking | §4.1, §8 |
| B1–B2 ≥ 3 methods, lexical + semantic | BM25, dense, XBRL lookup | §4.2, §6.1 |
| B3 automatic selection | router + weighted RRF | §4.2, §6.1 |
| B4 query kinds | exact, semantic, temporal, relational | §4.2; per-type results |
| B5–B6 from scratch + maths | BM25 (also MinHash) | §4.2 |
| C three tasks, one fine-tuned, baseline | intent classification (fine-tuned), semantic similarity, NLI | §4.3, §6.2 |
| D multi-step + dependency | decomposition, retry, trace; leave-one-source-out test | §4.4, §7.4 |
| E contradictions + separate sections + sources | rule + NLI module; answer sections | §4.6, §6.4 |
| F verification, evaluated separately | rule + NLI verifier; 60-claim evaluation | §4.7, §6.5 |
| G optimisation | 7 factors measured | §8 |
| Evaluation 1–10 | 50 questions, verified answers, evidence, separation, metrics, baselines, runtime, ablations, failure analysis, limitations | §5–§11 |
| App | Streamlit: upload, unseen questions, evidence, retrieval comparison | §1.3, §6.7 |
