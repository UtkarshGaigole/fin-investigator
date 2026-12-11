# Financial Disclosure Investigator

An NLP system that investigates SEC filings (10-K, 10-Q, 8-K earnings releases, XBRL data, PDFs) of
Apple, Microsoft, NVIDIA, Intel and AMD. It answers questions across documents with source references,
detects conflicting statements, and separates them from differences in reporting period, entity,
scope or terminology.

MSc NLP examination project (WS2026), Utkarsh Gaigole, SRH University Heidelberg.

## Status
| Component | Status |
|---|---|
| Corpus download (SEC EDGAR), provenance manifest | implemented, offline-tested; live run pending |
| Loaders: HTML, PDF, XBRL JSON, TXT | implemented, tested on synthetic fixtures |
| Metadata store (SQLite), exact-duplicate detection, incremental ingestion | implemented, tested |
| Retrieval, transformer components, investigation, verifier, UI | not started |

## Setup (Windows PowerShell)
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest -q
```
On macOS/Linux use `python3.11 -m venv .venv` and `source .venv/bin/activate`.

## Build the corpus
1. Set your name and e-mail for the SEC User-Agent (SEC requirement), so it never lands in git:
   `$env:SEC_USER_AGENT = "Your Name you@mail.com"` (macOS/Linux: `export SEC_USER_AGENT="Your Name you@mail.com"`).
2. `python scripts/download_corpus.py` downloads the filings plus `data/raw/manifest.jsonl` (provenance).
   Then `python scripts/download_pdfs.py` downloads the annual-report PDFs (sources in `docs/provenance.md`).
3. `python scripts/ingest_corpus.py` extracts text, chunks it and stores everything in `data/processed/investigator.db`.
4. `python scripts/inspect_store.py` prints a sanity report.

To add a new document later (incremental, no rebuild):
`python scripts/ingest_corpus.py path/to/file.pdf --skip-manifest --ticker AMD --form-type 10-K`

After a change to a loader or to `chunking` in the config, re-process the stored documents
(`ingest_corpus.py` skips files that are already stored):
`python scripts/reingest_pdfs.py html pdf` (no arguments: PDFs only). Metadata is kept; a failed file keeps its old version.
Only the chunk size changed? `python scripts/rechunk.py` re-chunks from the stored text in seconds, without parsing.

Keyword retrieval (BM25, written from scratch): `python scripts/eval_retrieval.py` prints Recall@10 and MRR on
`eval/queries.csv`, overall and per question type. The index is saved in `data/processed/bm25_index.json`;
new chunks are added to it, and it is rebuilt only when chunks were deleted (re-ingest, re-chunk).
Dense retrieval (`BAAI/bge-small-en-v1.5`, exact search) is evaluated in the same run; its embeddings are saved
in `data/processed/dense_index.npz` and only new chunks are embedded. Install the CUDA build of torch first (see
`requirements.txt`). `--rebuild` times both indexes built from scratch.
The same run also scores RRF (BM25 + dense, `retrieval/fusion.py`) and the rule-based router
(`retrieval/router.py`: method weights plus company and date filters from the question); settings in `retrieval:`.

## Project layout
```
config/            central configuration (all tunable values)
src/investigator/  package: acquisition/, ingestion/, store/ (more modules added per phase)
scripts/           command-line entry points
tests/             unit tests with synthetic fixtures
docs/              provenance record, architecture decision records (adr/), AI usage log
eval/              evaluation queries and ground truth (held out from all training/tuning)
data/              raw downloads and processed database (not committed; reproducible)
```

## Data and licensing
See `docs/provenance.md`. Filings are public SEC EDGAR documents, downloaded under SEC's fair-access
policy. The data is not redistributed in this repository; the download script reproduces it.
