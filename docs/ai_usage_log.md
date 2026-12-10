# AI Usage Declaration

Generative AI was used during development, as permitted by the examination brief.
This log records which components were AI-generated or AI-assisted, a summary of the
significant prompts (task descriptions, not transcripts), what I changed, and how I verified
the result. I am responsible for the correctness of everything submitted.

Tool: Claude (Anthropic, model Claude Opus 5.5), used as a coding and design assistant.

| Date | Component | Prompt summary (task given to the AI) | AI contribution | My changes | Verification |
|---|---|---|---|---|---|
| 2026-12-09 | Requirements checklist, domain choice | Break the exam brief into a requirements checklist; compare permitted domains on data access, licensing and evaluation feasibility | Draft checklist and domain comparison | Selected the financial domain and the five companies | Checked every item against the exam brief PDF; licence claims checked on the source websites |
| 2026-12-10 | Corpus feasibility check | Find examples of period, scope and terminology differences between 10-K, 10-Q and 8-K filings of Microsoft and Apple | Examples with filing references; draft cross-document questions | _fill in_ | _fill in: spot-checked figures against EDGAR_ |
| 2026-12-10 | `acquisition/edgar_client.py`, `scripts/download_corpus.py` | Write an EDGAR downloader that respects SEC fair access and writes a provenance manifest | Generated code | _fill in_ | Unit tests; live download on my laptop: _fill in result_ |
| 2026-12-10 | `ingestion/loaders.py`, `chunker.py`, `pipeline.py`, `store/metadata_store.py`, `scripts/ingest_corpus.py`, `scripts/inspect_store.py` | Write loaders for HTML, PDF and XBRL JSON, a chunker with citation offsets, and a SQLite store with exact-duplicate detection and incremental ingestion | Generated code | _fill in_ | 12 unit tests passing; `inspect_store.py` on the real corpus: _fill in result_ |
| 2026-12-10 | `tests/`, `docs/adr/ADR-001`, `ADR-004`, `docs/provenance.md`, `eval/README.md` | Write unit tests and document the domain, preprocessing and evaluation decisions | Generated drafts | _fill in_ | Read and checked against the code and sources |

## Corrections of AI output
| Date | What was wrong | How I found it | Fix |
|---|---|---|---|
| | | | |

## Not AI-generated
- Evaluation reference answers (`eval/queries.csv`): verified by me against the filings. Queries are written by me,
  except those marked `AI-drafted` in the `notes` column (drafted in the feasibility check, then checked and edited by me).
- _add further items_