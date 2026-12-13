# Requirement G: optimisation experiments

Run 2026-12-12/13, unattended. The official config, the generator logic and the verifier logic were not changed.
Every variation used command-line options or a copy. All indexes were built on scratch copies of
`data/processed/`, whose checksums were the same before and after the runs. Seed 42 was used throughout.
Raw results, scripts and logs are in `eval/experiments_g/`. Answers are in `eval/answers/g_*/`.

## Hardware

| | |
|---|---|
| GPU | NVIDIA GeForce RTX 5050 Laptop GPU, 8 GiB (8,151 MiB), driver 596.13 |
| CPU | AMD Ryzen 9 8940HX |
| RAM | 15.2 GiB |
| Software | Python 3.11.9, torch 2.11.0+cu128, sentence-transformers 6.3.0, faiss-cpu 1.16.1, Ollama 0.40.22 (see the warning in Part 2) |

## Part 1: retrieval (no LLM)

These runs score with the functions of `scripts/eval_retrieval.py` (`load_questions`, `score`) on the **48
questions with gold evidence**. Recall@10 counts a question as found when any gold chunk is in the top 10. MRR is
the reciprocal rank of the first correct chunk. **Router** means the system's router as `generation/answer.py`
builds it: `build_router(cfg, facts=True)`, which is frozen rules + TF-IDF type classifier + XBRL facts. One
question equals 0.021 of Recall@10.

### Chunk size (lenient scoring; each setting re-chunked and re-indexed on a copy)

| chunk / overlap (words) | chunks | over bge's 512 tokens | re-chunk¹ | BM25 build | dense encode (GPU) | BM25 R@10 / MRR | dense R@10 / MRR | router R@10 / MRR |
|---|---|---|---|---|---|---|---|---|
| 150 / 30 | 12,948 | 7 (0.1%) | 375 s | 0.8 s | 42.4 s | 0.375 / 0.221 | 0.479 / 0.304 | 0.667 / 0.397 |
| **250 / 50 (current)²** | 7,772 | 56 (0.7%) | 394 s | 0.7 s | 44.7 s | 0.396 / 0.284 | 0.625 / 0.373 | 0.771 / 0.516 |
| 400 / 80 | 4,866 | 2,655 (54.6%) | 377 s | 0.7 s | 30.6 s | 0.521 / 0.342 | 0.542 / 0.355 | 0.792 / 0.526 |

¹ The re-chunk time covers splitting, re-running entity/relation extraction and MinHash near-duplicate
detection, and it dominates the build. Splitting alone is not timed separately.
² This is the control: 250/50 re-chunked the same way as the other two settings. Its chunk texts and vectors are
identical to the stored index. It still scores slightly higher than the stored index (lenient dense 0.625 vs
0.604, router 0.771 vs 0.750) because after re-chunking the hand judgments are re-found by quote. A judged chunk
then becomes every overlapping chunk that contains the quote, which adds 9 gold chunks across q06, q07, q13, q16
and q50. The rows are therefore compared with this control, not with the stored index.

**What this means.** 150/30 is worse for every method: router −0.104 Recall@10 (5 questions), MRR −0.119.
400/80 helps BM25 (+0.125) and the router slightly (+0.021, one question), but it lowers dense Recall@10 (−0.083)
because 54.6% of its chunks run past bge's 512-token limit and their ends are never embedded. 250/50 is the only
setting with good dense retrieval and almost no truncation (0.7%). Build time hardly depends on chunk size.

### Embedding model (stored 250/50 chunks, 7,772; strict / lenient)

| model | dim | params | encode 7,772 chunks (GPU) | index size | token limit, chunks over it | dense search per question³ | dense R@10 / MRR, strict | lenient | router R@10 / MRR, strict | lenient |
|---|---|---|---|---|---|---|---|---|---|---|
| **bge-small-en-v1.5 (current)** | 384 | 33 M | 44.2 s | 11.4 MB | 512, 0.7% | 9.9 ms | 0.583 / 0.348 | 0.604 / 0.369 | 0.729 / 0.487 | 0.750 / 0.512 |
| bge-base-en-v1.5 | 768 | 109 M | 116.7 s | 22.8 MB | 512, 0.7% | 14.0 ms | 0.625 / 0.373 | 0.625 / 0.392 | 0.729 / 0.477 | 0.729 / 0.491 |
| all-MiniLM-L6-v2 | 384 | 23 M | 10.6 s | 11.4 MB | 256, **99.6%** | 9.6 ms | 0.438 / 0.155 | 0.458 / 0.164 | 0.646 / 0.414 | 0.688 / 0.430 |

³ This is question encoding plus the exact scan. The scan alone is 0.20 ms (small), 0.26 ms (base) or 0.19 ms
(MiniLM), so encoding the question dominates. The router search per question takes 16–19 ms for all three.
MiniLM gets no query prefix, as its model card specifies. The bge models get the configured instruction prefix.

**What this means.** bge-base improves dense-only retrieval by 0.042 strict Recall@10 (2 questions) and 0.025 MRR.
In the router that gain disappears: Recall@10 is the same strict and one question lower lenient, and MRR is
0.01–0.02 lower. Encoding takes 2.6× longer and the index is 2× larger. MiniLM is 4× faster to encode, but its
256-token limit truncates nearly every chunk, and dense Recall@10 drops by 0.15 and router Recall@10 by 0.06–0.08.
bge-small stays the best choice for the router.

### Exact vs approximate search (bge-small, 7,772 × 384 vectors = 11.4 MB)

The HNSW index is faiss-cpu `IndexHNSWFlat` with inner product, built single-threaded. Approximate recall@10 is
the overlap of its top 10 with the exact top 10, over the 50 questions. Search times exclude question encoding,
which is the same for both. The router filters with a faiss `IDSelectorBatch`.

| index | build | search per question | approx. recall@10 vs exact | dense R@10 / MRR, strict | lenient | router R@10 / MRR, strict |
|---|---|---|---|---|---|---|
| **exact numpy (current)** | none | 0.139 ms | 1.000 | 0.583 / 0.348 | 0.604 / 0.369 | 0.729 / 0.487 |
| HNSW M=16, efC=100, efSearch 10 | 0.47 s | 0.023 ms | 0.842 | 0.500 / 0.278 | 0.521 / 0.301 | 0.729 / 0.488 |
| HNSW M=16, efC=100, efSearch 32 | 0.47 s | 0.051 ms | 0.972 | not run | not run | not run |
| HNSW M=16, efC=100, efSearch 64 | 0.47 s | 0.059 ms | 0.994 | 0.583 / 0.348 | 0.604 / 0.369 | 0.729 / 0.488 |
| HNSW M=16, efC=100, efSearch 128 | 0.47 s | 0.116 ms | 0.998 | not run | not run | not run |
| HNSW M=32, efC=200, efSearch 10 | 0.90 s | 0.024 ms | 0.886 | 0.562 / 0.339 | 0.583 / 0.359 | 0.729 / 0.487 |
| HNSW M=32, efC=200, efSearch 64 | 0.90 s | 0.068 ms | 0.996 | 0.583 / 0.348 | 0.604 / 0.369 | 0.729 / 0.487 |
| HNSW M=32, efC=200, efSearch 128 | 0.90 s | 0.135 ms | 1.000 | not run | not run | not run |

The router asks the dense index for 100 candidates, and the HNSW search uses efSearch = max(efSearch, k). In the
router the HNSW search therefore always runs at efSearch ≥ 100, which is why the router rows do not move.

**What this means.** At 7,772 vectors the exact scan already takes 0.14 ms, about 1% of the time to encode the
question. HNSW at efSearch 64 gives the same Recall@10 and MRR as exact search (99.4–99.6% top-10 overlap) and
saves about 0.08 ms per question. At efSearch 10 it is 6× faster but drops 4 questions in dense-only retrieval.
An approximate index is not worth it at this corpus size. It would start to matter only around the
"switch to FAISS past ~1M chunks" point noted in `retrieval/dense.py`.

## Part 2: generation (50 questions, `scripts/generate_answers.py` with options)

> **Answer quality here is the automatic key-number score, not human labels.** The score is the mean share of
> the gold answer's key numbers found in the final answer, on the **28 answerable questions whose gold answer
> contains numbers** (one question = 0.036). Against the human labels it agreed on 24/33 questions and is reliable
> at 0 and 1 (`eval/answer_report.md`). Treat differences of a few hundredths as noise (see the noise band below).

> **Warning: Ollama updated itself during the work.** It went from 0.40.21 to 0.40.22 at 23:33 on 2026-12-12,
> after the official run `qwen3_4b_seed42_run1` (22:18) and its run1 = run2 check. Every run below uses 0.40.22.
> Seed 42 no longer gives identical output. Two reruns of the unchanged baseline config matched run1 on only 22/50
> answers, and they differ from each other too (16 vs 14 abstentions). Prompts were identical: for example, q01 had
> 3,167 prompt tokens in both runs and a different wording ("led by" vs "run by"). The three baseline rows below
> therefore form the **noise band**. A variant counts as different only if it falls outside that band.

Memory is the model's size and placement in `ollama ps`, sampled every 20 s during the run (every sample agreed).
"GPU peak" is the total GPU memory used, which includes the retriever and NLI models in the Python process.
Latency is measured per question and includes retrieval, generation, verification and any retry round.
Token figures come from the last LLM call of each question.

| run | key-number score (28) | all numbers found | correct abstention (5) | false abstention (45) | accept / partial / abstain | retry rounds | supported claims (rejected / uncertain) | latency median / p90 | generation median | prompt tokens median | output tok/s median | Ollama call failures | ollama ps | GPU peak |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **baseline run1** (official, Ollama 0.40.21) | **0.468** | 8 | 5 | 10 | 16 / 19 / 15 | 16 | 61 (16 / 24) | 8.7 / 12.8 s | 6.1 s | 4,406 | 78.4 | 0 | 3.9 GB, 100% GPU⁴ | not logged |
| baseline rerun (0.40.22) | 0.438 | 8 | 5 | 11 | 18 / 16 / 16 | 16 | 58 (17 / 24) | 7.7 / 13.0 s | 5.7 s | 4,342 | 79.7 | 0 | 3.9 GB, 100% GPU | 5,151 MiB |
| baseline rerun 2 (0.40.22) | 0.451 | 8 | 5 | 9 | 18 / 18 / 14 | 15 | 60 (15 / 23) | 7.9 / 12.1 s | 5.7 s | 4,342 | 79.3 | 0 | 3.9 GB, 100% GPU | 5,407 MiB |
| *noise band (3 runs)* | *0.438–0.468* | *8* | *5* | *9–11* | *abstain 14–16* | *15–16* | *58–61* | *7.7–8.7 s* | | | | | | |
| k = 4 | 0.355 | 6 | 4 (q25 answered) | 12 | 18 / 16 / 16 | 13 | 58 (11 / 22) | 5.6 / 12.1 s | 4.8 s | 2,334 | 86.8 | 0 | 3.9 GB, 100% GPU | 5,127 MiB |
| k = 12 | 0.268 | 3 | 5 | 15 | 15 / 15 / 20 | 17 | 43 (33 / 20) | 8.6 / 23.8 s | 6.5 s | 5,459 | 76.2 | 1 (q49, timeout) | 3.9 GB, 100% GPU | 5,213 MiB |
| num_ctx = 4096 (k = 8) | 0.098 | 2 | 5 | 31 | 6 / 8 / 36 | 24 | 21 (96 / 12) | 17.2 / 244.2 s | 7.7 s | 2,050 | 84.2 | 5 (timeouts) | 3.2 GB, 100% GPU | 4,547 MiB |
| qwen3:1.7b | 0.382 | 6 | 4 (q25 answered) | 9 | 13 / 24 / 13 | 18 | 66 (32 / 26) | 5.4 / 10.6 s | 4.7 s | 4,563 | 148.6 | 0 | 2.2 GB, 100% GPU | 3,737 MiB |
| qwen3:8b | 0.396 | 5 | 5 | 13 | 19 / 13 / 18 | 15 | 53 (33 / 24) | 8.0 / 17.3 s | 7.1 s | 4,311 | 54.5 | 0 | 6.2 GB, 100% GPU | 7,527 MiB |

⁴ This is the run1 model as `ollama ps` showed it at the start of this session (qwen3:4b, context 8192). run1
itself did not log memory.

Folders: `eval/answers/qwen3_4b_seed42_run1` (baseline), and `g_qwen3_4b_baseline_rerun`, `…_rerun2`,
`g_qwen3_4b_k4`, `g_qwen3_4b_k12`, `g_qwen3_4b_ctx4096`, `g_qwen3_1.7b`, `g_qwen3_8b`.

### Retrieval depth (top_k_evidence)

**What this means.** k = 4 halves the prompt (2,334 vs 4,342 tokens) and cuts median latency by about 2 s. The
key-number score falls below the noise band (0.355 vs 0.438–0.468), and one unanswerable question (q25) gets
answered. k = 12 is worse on every quality measure: score 0.268, false abstentions 15 vs 9–11, rejected claims 33
vs 15–17. The p90 latency doubles to 23.8 s, two prompts land within 5% of the 8,192 context (7,824 and 8,136
tokens), and one call times out. Within this range, k = 8 is the best setting measured.

### Context length (num_ctx)

**What this means.** At k = 8, **27/50 prompts are longer than 4,096 tokens** (measured at num_ctx 8192). With
num_ctx 4096, Ollama did not fail on them. It **silently truncated** them: 25 prompts report exactly 2,050 prompt
tokens, so about half the context was kept. That covers 22 of the 27 long prompts plus 3 retry-round prompts. The
other 5 long prompts hit the 120 s timeout twice (no token count returned), which gives the 244 s p90. Several
truncated questions also produced runaway output of 3,489–6,768 tokens (mq02, q22, q35, q40). Quality collapses: score 0.098, false abstention 31/45, rejected claims 96.

The generator's guard ("prompt may be truncated" when prompt tokens ≥ 95% of num_ctx) **fired only twice**,
because Ollama reports the token count after truncation. That count says nothing about the cut. num_ctx 8192 is
required at k = 8. Note also that two k = 12 prompts already sit within 5% of 8,192.

### Model size

**What this means.** qwen3:1.7b runs output at 1.9× the speed (149 vs 79 tok/s) and needs 2.2 GB instead of
3.9 GB. Median latency drops to 5.4 s, while generation time falls less because it writes more (313 vs about 180
output tokens). Its score (0.382) is below the band. It answered one unanswerable question (q25), and its claims
are rejected twice as often (32 vs 15–17), so the verifier is doing more of the work. qwen3:8b **fits 100% on the
GPU** at num_ctx 8192 (6.2 GB; 7,527 of 8,151 MiB used with the retriever and NLI loaded), but it is **not better
on these measures**. Its score is 0.396, below the 4B band. False abstentions are 13 and rejected claims 33. It
generates at 54.5 tok/s and its p90 latency is 17.3 s. On this automatic score and this hardware, 4B gives the
best quality of the three sizes. Only human labels could rule out that 8B's answers are better in ways the
key-number score does not capture.

## Caveats

- **Small samples.** Part 1 uses 48 questions (0.021 per question). The Part 2 score uses 28 questions (0.036 per
  question), and its abstention rates use 45 and 5 questions.
- **Not bit-reproducible.** Generation was not reproducible at seed 42 under Ollama 0.40.22 (see the warning
  above). Each variant ran once, so read single-run differences against the 3-run noise band.
- **Automatic score only.** Part 2 quality uses the automatic score, which has been checked against human labels
  for the official run only.
