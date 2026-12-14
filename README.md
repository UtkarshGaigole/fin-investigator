# Financial Disclosure Investigator

An NLP system that investigates SEC filings of Apple, Microsoft, NVIDIA, Intel and AMD: 10-K and 10-Q reports,
8-K earnings press releases, XBRL financial data and annual-report PDFs. It answers questions across documents with
cited evidence, checks every claim with an independent verifier, and detects conflicting statements while separating
them from differences in reporting period, entity, scope, terminology, rounding or a later recast.

MSc NLP examination project (WS2026), Utkarsh Gaigole, SRH University Heidelberg.

**Pipeline.** Download (SEC EDGAR + company PDFs) → extraction and chunking (HTML, PDF, XBRL) → SQLite store with
exact and MinHash near-duplicate detection, document classifier, spaCy entities and pattern relations → retrieval
(BM25 from scratch, dense bge-small, RRF, a rule-based router with a question-type classifier, an XBRL number lookup,
optional multi-step decomposition) → answer generation with a local LLM (qwen3:4b via Ollama, JSON with cited
claims) → claim verifier (numbers, periods, companies, NLI) with one retry round → contradiction module → Streamlit app.

**Results:** every measured number is in [docs/results_summary.md](docs/results_summary.md); design decisions in
[docs/decisions.md](docs/decisions.md); errors and their causes in [docs/failure_analysis.md](docs/failure_analysis.md).

---

## 1. Requirements

| | tested with | notes |
|---|---|---|
| OS | Windows 11 | macOS/Linux should work (paths and commands below give both); not tested |
| Python | **3.11.9** | 3.11 required (the package pins were resolved on 3.11) |
| RAM | 15.2 GB | **about 16 GB recommended**: the app takes ~5.2 GB, qwen3:4b another ~3.9 GB |
| GPU | NVIDIA RTX 5050 Laptop, 8 GB, CUDA 12.8 build of torch | **optional**. On CPU everything runs; encoding the 7,772 chunks takes ~9 min instead of ~1.3 min, and Ollama answers are much slower |
| Disk | ~0.2 GB data + ~3 GB Python packages (CUDA torch) + 2.5 GB for qwen3:4b | |
| Ollama | **0.40.21** (official answer run) and 0.40.22 (later runs) | model `qwen3:4b`, id **359d7dd4bcda** |
| Network | SEC EDGAR, Hugging Face (models on first use), GitHub (spaCy model), ollama.com | |

## 2. Installation

```powershell
git clone <repo-url> fin-investigator
cd fin-investigator
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip

# GPU only: install the CUDA build of torch first (skip on a CPU-only machine)
pip install torch==2.11.0 --index-url https://download.pytorch.org/whl/cu128

pip install -r requirements.txt
python -m pytest -q
```

macOS/Linux: `python3.11 -m venv .venv` and `source .venv/bin/activate`; skip the CUDA line or use the index URL for your
CUDA version. `requirements.txt` pins the exact versions used for the results.

**Notes**

- **CUDA torch.** Without the CUDA line pip installs the CPU build from PyPI. Check with
  `python -c "import torch; print(torch.__version__, torch.cuda.is_available())"` (expected `2.11.0+cu128 True`).
- **spaCy model.** `en_core_web_sm` 3.8.0 is installed from a GitHub release URL in `requirements.txt`. If pip reports
  *"Wheel 'en-core-web-sm' … is invalid"* (pip got 0 bytes, seen in the fresh-clone test), download
  [the wheel](https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl)
  in a browser and run `pip install path\to\en_core_web_sm-3.8.0-py3-none-any.whl`, then repeat
  `pip install -r requirements.txt`.
- **Hugging Face models** (bge-small-en-v1.5, nli-deberta-v3-small, distilbert-base-uncased) download on first use.
  On Windows a warning about symlinks is harmless (`$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"` hides it).
- **Tests.** 120 tests, all with synthetic fixtures; no downloaded corpus, `models/` folder or Ollama is needed (the
  LLM calls are mocked). Seven tests need a Hugging Face model and skip when it cannot be downloaded
  (`test_contradiction` NLI test, 3 in `test_dense`, 2 in `test_query_type`, and `test_train_split.py::
  test_leak_check_with_the_real_model`).

## 3. Ollama (answer generation)

1. Install Ollama from <https://ollama.com/download> and start it (tray icon on Windows).
2. Pull the model: `ollama pull qwen3:4b`. Check with `ollama list` (id `359d7dd4bcda`) and `ollama --version`.
3. Recommended server settings (one model, one request at a time, model kept loaded):

   ```powershell
   setx OLLAMA_NUM_PARALLEL 1
   setx OLLAMA_MAX_LOADED_MODELS 1
   setx OLLAMA_KEEP_ALIVE 1h
   ```
   (macOS/Linux: `export …` in the shell that starts `ollama serve`.) Quit Ollama from the tray and start it again so
   it reads them.
4. **Windows: `ollama` not found.** A terminal that was open before the install does not see the new PATH. Open a
   new terminal (restart VS Code if it was running), or call it by its full path:
   `& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" pull qwen3:4b`.

The generator talks to `http://localhost:11434` (`generation` in `config/config.yaml`: qwen3:4b, think off,
temperature 0, **seed 42**, **num_ctx 8192**; a smaller context silently truncates the prompts). **Reproducibility:**
seed 42 gave identical answers run to run on Ollama 0.40.21, but not after the automatic update to 0.40.22
(22/50 answers identical). To reproduce the official run exactly, use 0.40.21 and turn off Ollama's auto-update.

## 4. Getting the data

The filings and PDFs are not redistributed in this repository (`docs/provenance.md`).

1. **SEC User-Agent** (SEC fair-access policy: name and e-mail). Set it in the environment so it never lands in git;
   the download stops without it:
   ```powershell
   $env:SEC_USER_AGENT = "Your Name you@mail.com"        # macOS/Linux: export SEC_USER_AGENT="Your Name you@mail.com"
   ```
2. **Filings:** `python scripts/download_corpus.py` → `data/raw/<TICKER>/…` (per company 2 × 10-K, 4 × 10-Q, 4 results
   8-Ks with their EX-99.1 press release, XBRL companyfacts; plus the AMD 10-K/A) and `data/raw/manifest.jsonl`
   (URL, SHA-256, size, time). Safe to re-run.
3. **PDFs:** `python scripts/download_pdfs.py` → `data/raw/pdf/` (5 files). `MSFT_FY2026_8K_segment_recast.pdf` must be
   downloaded by hand: the script prints the link and the file name; save it to `data/raw/pdf/` and run the script
   again so it is added to the manifest. Compare the SHA-256 values with `docs/provenance.md`.

## 5. Building the store and the indexes

```powershell
python scripts/ingest_corpus.py          # text, chunks, facts, entities/relations, MinHash pairs -> data/processed/investigator.db
python scripts/inspect_store.py          # sanity report
python scripts/train_doc_classifier.py   # leave-one-company-out evaluation; saves models/doc_type.pkl, fills doc_class
python scripts/eval_retrieval.py         # builds and saves the BM25 and dense indexes on first run, then evaluates
```

Expected store: 62 documents, 7,772 chunks, 139,104 XBRL facts. `data/processed/bm25_index.json` and
`dense_index.npz` are built on first use (dense: ~80 s on the GPU, ~9 min on CPU) and then only extended with new
chunks. `python scripts/eval_retrieval.py --rebuild` times a build from scratch.

**`models/` is not in git.** Rebuild it with:
- `python scripts/train_doc_classifier.py` → `models/doc_type.pkl` (document type of uploaded files; optional: without
  it, uploads get no document type);
- `python scripts/train_query_classifier.py` → `models/query_type/` (fine-tuned encoder; only used with
  `retrieval.router.classifier: bge`. The default `tfidf` trains itself from `train/query_types.csv` in 0.1 s).

Adding a document later (incremental, no rebuild):
`python scripts/ingest_corpus.py path\to\file.pdf --skip-manifest --ticker AMD --form-type 10-K`.
After a change to a loader: `python scripts/reingest_pdfs.py html pdf`; after a change of chunk size only:
`python scripts/rechunk.py`. `python scripts/extract_entities.py` fills entities and relations for documents that
have none.

## 6. Running the evaluation (in this order)

The evaluation data is in `eval/` (see `eval/README.md`); the training questions are in `train/` (`train/README.md`).
Scripts that write into `eval/` overwrite the committed result files; the hand-labelled sheets refuse to be
overwritten.

| # | command | needs | output |
|---|---|---|---|
| 1 | `python -m pytest -q` | – | 120 tests |
| 2 | `python scripts/eval_retrieval.py` | store | BM25 (stop words kept / removed), dense, RRF, 4 router versions, multi-step; strict and lenient; set 1 / set 2 / all (EXP-001…009). `--verified-only`: sensitivity check with verified judgments only (`eval/results/retrieval_verified_only.txt`) |
| 3 | `python scripts/eval_dedup.py` | store | near-duplicate pairs, planted duplicates, estimate accuracy |
| 4 | `python scripts/train_doc_classifier.py` | store | document classifier (leave-one-company-out) |
| 5 | `python scripts/train_query_classifier.py` | GPU recommended | TF-IDF vs DistilBERT vs bge-small, 3 seeds |
| 6 | `python scripts/extract_entities.py` | store | entity / relation counts; `eval/relations_sample.csv` (kept once labelled) |
| 7 | `python scripts/eval_contradiction.py` | store | v1, v2, NLI alone, cosine baseline on `eval/contradiction_pairs_draft.csv` |
| 8 | `python scripts/generate_answers.py --out my_run` | Ollama | 50 answers in `eval/answers/my_run/`. The official run is `qwen3_4b_seed42_run1`; `--no-retry --out my_run_noretry` for the retry ablation |
| 9 | `python scripts/eval_verifier.py answers`; `python scripts/eval_verifier.py noretry --a my_run_noretry --b my_run` | 8 | abstention and retry of the official run; retry ablation (`--a` = without retry, `--b` = with; defaults: the official seeded runs) |
| 10 | `python scripts/eval_verifier.py methods`, then `errors` | Ollama (LLM method) | verifier vs citation / NLI / LLM self-check on the 60 labelled claims (`eval/verifier_claims.csv`, from the frozen run `eval/answers/qwen3_4b/`) |
| 11 | `python scripts/basic_rag.py`, then `python scripts/eval_answers.py auto` and `apply` | Ollama | basic RAG baseline, automatic key-number score, human-label report (`eval/answer_report.md`) |
| 12 | `python scripts/eval_dependency.py` | Ollama | evidence-dependency test → `eval/dependency/` |
| 13 | `eval/experiments_g/` | Ollama, GPU | requirement-G experiments; see below |

Single question from the command line: `python scripts/answer.py "What were Apple's total net sales in fiscal 2025?"`.

`--help` works for `ingest_corpus`, `answer`, `generate_answers`, `basic_rag`, `eval_verifier`, `eval_answers` and
`eval_dependency`. The other scripts take no options or read `sys.argv` directly and **start immediately**; their
usage is in the docstring at the top of each file.

**Requirement G** (`eval/experiments_g.md`). `exp_retrieval.py` (chunk size, embedding model, HNSW) and the
generation variants (`run_gen.sh`, `with_config.py`, `config_gen.yaml`, `score_runs.py`) are kept as the record of
the runs: they contain the absolute paths of the machine they ran on (project folder and a scratch copy of
`data/processed/`). To repeat them, edit those paths first; they never write to `data/processed/`.

## 7. Running the app

```powershell
streamlit run app/app.py
# another config, e.g. pointing at a copy of the database:
streamlit run app/app.py -- --config path\to\config.yaml
```

- First start loads the indexes and models (~15–20 s). The sidebar shows the model, Ollama status, corpus size and
  free RAM (warning below 2 GB).
- Press **Warm up model** once before the first question: it loads qwen3:4b with the same options as the answer call
  (num_ctx 8192), ~6 s. Without it the first question also pays the model load.
- Tabs: **Ask** (answer, supported / rejected claims, conflicts, evidence with SEC links, latency, multi-step trace),
  **Compare retrieval** (BM25, dense, facts, RRF, router side by side), **Documents** (upload a file → indexed
  incrementally; "Remove uploaded documents" removes only uploaded ones).
- Uploading writes to the configured database. Use a copied database (`--config`) for experiments.

## 8. Repository structure

```
app/app.py                   Streamlit demo
config/config.yaml           every tunable setting (paths, corpus, chunking, retrieval, generation, verifier)
src/investigator/
  acquisition/               SEC EDGAR client
  ingestion/                 loaders (HTML, PDF, XBRL JSON, TXT), chunker, ingestion pipeline
  store/                     SQLite metadata store, exact duplicates, restatement candidates
  dedup/                     MinHash + LSH near-duplicates
  classify/                  document-type and question-type classifiers
  extraction/                spaCy entities, pattern relations
  retrieval/                 BM25, dense, RRF fusion, router, XBRL facts lookup, multi-step
  contradiction/             numeric layer (XBRL) and rule + NLI layer
  generation/                evidence building, Ollama call, answer object
  verification/              claim verifier
  demo.py                    upload / remove logic of the app
scripts/                     command-line entry points (download, ingest, train, evaluate, answer)
tests/                       unit tests with synthetic fixtures (tests/fixtures/)
train/                       training questions of the question-type classifier, sampling and leak check
eval/                        evaluation questions, judgments, review sheets, answer runs, reports
  answers/<run>/             one JSON per question per run (official: qwen3_4b_seed42_run1)
  experiments_g/             requirement-G scripts, raw results, logs
  dependency/                evidence-dependency test runs
docs/                        results summary, decisions, failure analysis, ADRs, provenance, AI usage log
data/                        raw downloads and processed store (not in git)
models/                      trained classifiers (not in git)
```

## 9. Where the results are

| what | file |
|---|---|
| all results in one place | `docs/results_summary.md` |
| design decisions | `docs/decisions.md` (and `docs/adr/`) |
| failure analysis | `docs/failure_analysis.md` |
| retrieval | `scripts/eval_retrieval.py` output; summary §3 |
| verifier | `eval/verifier_methods.csv`, `eval/verifier_errors.md` |
| answer quality | `eval/answer_report.md`, `eval/answer_human.csv`, `eval/answer_auto.csv` |
| requirement G | `eval/experiments_g.md` |
| evidence dependency | `eval/dependency_test.md` |
| which answer run is official | `eval/README.md` |
| data sources and licence | `docs/provenance.md` |
| use of AI tools | `docs/ai_usage_log.md` |

## 10. Reproducibility record

| | value |
|---|---|
| Python | 3.11.9 |
| Packages | `requirements.txt` (pinned); torch 2.11.0+cu128 |
| LLM | Ollama 0.40.21 (official run, 12 Dec 2026), 0.40.22 (later runs); `qwen3:4b`, id 359d7dd4bcda |
| Seeds | 42 everywhere (generation, sampling, MinHash, classifiers; DistilBERT/bge-small also 43, 44) |
| Hardware | RTX 5050 Laptop GPU 8 GB, AMD Ryzen 9 8940HX, 15.2 GB RAM |

Tag `v1.0-evaluated` (commit 5e439cf) marks the evaluated system. The answer-level results (the official run,
verifier evaluation, answer quality, requirement G, dependency test) were produced on 12–13 Dec with the same
configuration and the same generator and verifier logic, before the tag was set. The tag adds only the code-audit
fixes (upload validation, data safety, crash protection), which do not touch the answer path; after them, the
retrieval and contradiction evaluations were re-run and gave identical outputs (apart from timings). The answer runs
cannot be re-run identically on Ollama 0.40.22 (see the note in §3); they are reproducible only on Ollama 0.40.21.
Later commits change only the app's presentation and the documentation, and add the optional `--verified-only`
check. All results use `config/config.yaml` as committed; experiments that vary a setting do so in their scripts or
on scratch copies and leave the config unchanged.

## Credits and licences

External models and libraries used. A licence is given only where it was checked in the installed package metadata
or the model card / model files in the local cache.

**Models**

| model | used for | licence |
|---|---|---|
| `BAAI/bge-small-en-v1.5` | dense retrieval, question-type classifier, leak checks | MIT (model card) |
| `BAAI/bge-base-en-v1.5` | requirement G, embedding comparison | MIT (model card) |
| `sentence-transformers/all-MiniLM-L6-v2` | requirement G, embedding comparison | Apache-2.0 (model card) |
| `cross-encoder/nli-deberta-v3-small` | NLI in the verifier and the contradiction module | see the model card |
| `distilbert-base-uncased` | question-type classifier comparison | see the model card |
| `qwen3:4b` (also `qwen3:1.7b`, `qwen3:8b` in requirement G), via Ollama | answer generation | Apache-2.0 (licence file shipped with the Ollama model) |
| spaCy `en_core_web_sm` 3.8.0 | named entities | MIT (package metadata) |

**Software and libraries** (versions in `requirements.txt`; licences from the package metadata)

| package | licence |
|---|---|
| torch | BSD-3-Clause |
| sentence-transformers | Apache-2.0 |
| transformers | Apache-2.0 |
| spaCy | MIT |
| scikit-learn | BSD-3-Clause |
| numpy | BSD-3-Clause (with bundled 0BSD, MIT, Zlib, CC0-1.0 parts) |
| pandas | BSD-3-Clause |
| streamlit | Apache-2.0 |
| pdfplumber | MIT |
| beautifulsoup4 | MIT |
| lxml | BSD-3-Clause |
| PyYAML | MIT |
| requests | Apache-2.0 |
| psutil | BSD-3-Clause |
| faiss-cpu | MIT |
| rank-bm25 (reference check only) | Apache-2.0 |
| pytest | MIT |
| Ollama (runtime) | not verified locally (no licence file in the installation) |

## Data and licensing

Filings are public SEC EDGAR documents, downloaded under SEC's fair-access policy; the PDFs are company publications
used locally for academic research. Neither is redistributed here; the download scripts reproduce them
(`docs/provenance.md`).