# Training data: question-type classifier

`query_types.csv` holds 420 questions (60 per type, 7 types) for training a classifier that recognises the
**type** of a question. It learns the type only, not the answer, so there are no gold answers.
The evaluation set (`eval/queries.csv`) is kept strictly separate (requirement EV4, see `eval/README.md`).

## How the questions were created

AI-written (Claude), from randomly sampled passages of our own corpus:

1. `python train/sample_passages.py` samples 300 chunks from `data/processed/investigator.db` (seed 42):
   15 per company (AAPL, AMD, INTC, MSFT, NVDA) and document type (10-K, 10-Q, press release, annual report PDF).
   It skips evaluation evidence (see below) and chunks that are mostly boilerplate (forward-looking-statement
   disclaimers, trademark notices, tables of contents, cover pages, exhibit lists, chunks under 40 words).
   Output: `sampled_passages.jsonl`.
2. About 60 questions per type were written from these passages, following the definitions below. Every question
   except the unanswerable ones points to its source chunk (`source_chunk_id`, `source_accession_or_file`).
   All written questions are in `query_types_draft.csv`.
   - Mixed lengths (5 to 23 words) and styles: full sentences, casual questions, keyword-style queries.
   - All 5 companies used about equally (86 to 91 questions each); 19 questions name two or more companies.
   - 6 hard cases per type (`hard_case = yes`): questions close to another type's boundary, labelled by the
     priority rule.
   - The evaluation questions were read first, and their topics were avoided: e.g. TSMC, Samsung, OpenAI,
     export controls, Altera, who leads cybersecurity, headcount, Microsoft's segments and LinkedIn, remaining
     performance obligations, Greater China share, and the evaluation's revenue and margin figures.
3. `python train/check_leakage.py` removes questions that are too close to an evaluation question and writes the
   final `query_types.csv`.

`created_by = "Claude Code"` on every row. The questions were not checked for answerability: only the type label
matters for training.

## Type definitions

| Type | Definition |
|---|---|
| exact | Names a specific section, heading, note, quoted term or document part, and asks what it says |
| semantic | Asks how a company describes or explains a topic, in different words than the filing uses; no specific period or figure |
| temporal | Asks for one company's value or fact in a specific or latest period, or its change between periods |
| relational | Asks about relationships between entities (supplier, customer, partner, competitor, subsidiary, investor), or which of several companies have a given relationship |
| multi_hop | Needs two or more facts from different documents or periods of the same company combined |
| contradiction | Asks whether two statements or figures (from two documents, periods or sources) agree, are consistent, or were changed |
| unanswerable | Asks for something the corpus cannot contain: future periods, companies not in the corpus, undisclosed figures, or a false premise |

Questions about possible risks or what could happen are answerable (semantic): companies describe them in their
risk factors. Only future facts (actual future figures or events) are unanswerable.

**Priority rule.** If a question fits two types, it gets the one the search needs most:
unanswerable > contradiction > multi_hop > relational > temporal > exact > semantic.
Example boundary: a change between two periods that one table shows is *temporal*; one that needs two documents is
*multi_hop*.

## How the evaluation set was kept separate

| Step | Result |
|---|---|
| Evaluation evidence excluded from sampling: every chunk a `gold_evidence` quote matches (strict: the listed filing; lenient: any filing of the same company), plus every chunk judged "yes" in `eval/pooled_judgments.csv`. Same matching code as `scripts/eval_retrieval.py`. | 188 chunks excluded |
| Leak check, rule 1: cosine similarity to any evaluation question > 0.85 (bge-small, no query prefix) | 17 removed |
| Leak check, rule 2: 5 or more consecutive words shared with an evaluation question | 13 removed |
| Total removed (one question broke both rules), with the matched evaluation question: `removed_leaks.csv` | 29 of 449 written |
| Replacements written for the removed questions, then checked again | 60 per type, 420 total |
| Removed after the author's review: tr311 and tr333 (contradiction, about later changes to filed figures); replaced by tr450 and tr451 on other topics, then checked again | 60 per type, 420 total |
| Highest similarity left | 0.848 (tr118 vs q11) |

`eval/` was only read, never changed. Tests (`tests/test_train_split.py`) check that excluded chunks never
appear in the sample, and that the leak check removes planted near-copies of an evaluation question (with a
stand-in encoder and with the real model).

**When evaluation questions are added** (the target is 55), run `check_leakage.py` again. Sampling should also be
rerun only if the new evidence chunks matter: a passage that is now evidence may have been used as inspiration.

## Human agreement check

`python train/sample_for_review.py` picked 10 questions per type (70, seed 42), shuffled, without our label, into
`review_sample.csv`. The author fills in `my_label` without looking at `query_types.csv`; running the script again
prints the agreement overall and per type, Cohen's kappa, and every disagreement.

| | Result |
|---|---|
| Agreement overall | 92.9% |
| Cohen's kappa | 0.92 |
| Weakest type(s) | semantic |

## Files

| File | Made by | Content |
|---|---|---|
| `sample_passages.py` | | Step 1: sampling |
| `sampled_passages.jsonl` | `sample_passages.py` | 300 source passages: chunk_id, accession_or_file, ticker, doc_type, section, text |
| `query_types_draft.csv` | written by Claude | All 449 written questions (minus tr311, tr333, plus tr450, tr451), before the leak check |
| `check_leakage.py` | | Step 3: leak check |
| `query_types.csv` | `check_leakage.py` | **The training set**: 420 questions |
| `removed_leaks.csv` | `check_leakage.py` | The 29 removed questions, with their closest evaluation question and the reason |
| `sample_for_review.py` | | Step 4: human check |
| `review_sample.csv` | `sample_for_review.py` + author | 70 questions to label by hand |

Columns of `query_types.csv`: `train_id, question, query_type, ticker(s), source_chunk_id,
source_accession_or_file, hard_case, created_by`.

Reproduce: `python train/sample_passages.py`, then `python train/check_leakage.py` (fixed seed 42 everywhere;
the questions themselves are hand-written data, not regenerated).
