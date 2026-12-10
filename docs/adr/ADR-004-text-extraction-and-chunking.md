# ADR-004 Text extraction, storage and chunking (requirement A8)

**Status:** accepted for v1; chunk size is re-decided from the experiment in requirement G.

## Extraction
- **HTML filings** (inline XBRL). Hidden `ix:header` blocks are removed: they hold machine metadata that
  would add noise to retrieval. Inline tags inside a paragraph are joined so sentences are not broken.
  **Tables are kept**, each row flattened to `label | value | value`, and stray `$`, `%`, `(`, `)` cells are
  merged into their numbers. Reason: most financial facts are in tables; dropping them loses the evidence,
  and keeping a row on one line keeps the number next to its label for both BM25 and embeddings.
- **PDF.** Page-by-page text extraction with page offsets, so evidence can be cited by page.
  Limitation: PDF tables lose their column structure. Numbers for verification therefore come from XBRL/HTML.
- **XBRL JSON.** Not prose, so it is not chunked. It becomes rows of a `facts` table
  (entity, concept, unit, value, period, form, accession) for exact numeric lookup and verification.

## Normalisation choices
- Whitespace collapsed, empty lines dropped. **No lower-casing, stop-word removal or stemming at storage time.**
  Those are retrieval-specific choices (BM25 tokeniser) and stay reversible because the original text is stored.
- Section headings (`Item 1A. Risk Factors`) are detected and attached to chunks: they support exact-term
  queries ("risk factors") and precise citations. Table rows (e.g. the table of contents) are ignored.

## Duplicates
- Exact duplicates: SHA-256 of lower-cased, whitespace-normalised text; checked at insert time.
- Near duplicates: MinHash/LSH (Friday).

## Chunking
- Fixed windows of 250 words with 50-word overlap (configurable).
- Why: simple, deterministic and easy to vary in the experiment; the overlap protects facts at boundaries.
- Limitation: can split sentences and tables. Alternatives (sentence- or section-aware chunking) are
  compared in the chunk-size experiment if time allows.
- Each chunk stores char offsets, section and page → every answer can cite the exact passage.

## Storage
SQLite (standard library, single file, SQL filters on company/form/period for temporal queries).
