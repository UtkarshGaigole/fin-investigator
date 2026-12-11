# ADR-008 PDF word spacing: `x_tolerance=2` in pdfplumber

**Status:** accepted. Extends the PDF part of ADR-004 and the fake-bold fix (`dedupe_chars(tolerance=1.5)`).

## Problem
Chunks from `MSFT_FY2026_annual_report.pdf` had no spaces between words:
`Microsoftisuniquelypositionedtodothis`, `(Inmillions)`.

## Cause
That PDF stores no space characters. Words are only separated by a gap in their x position.
pdfplumber starts a new word when the gap between two characters is larger than `x_tolerance`
(default 3 pt). Measured gaps in the MSFT report:

| Text | Font | Gap between letters | Gap between words |
|---|---|---|---|
| body text, page 3 | Segoe UI 10 pt | about 0 pt (±0.1) | 2.7–2.85 pt |
| table header, page 9 | Segoe UI Bold 8 pt | about 0 pt | 2.2 pt |

The word gaps are below 3 pt, so the default glues the words together. The gap between letters is
about 0, so any value clearly above 0 and below 2.2 separates words.

## Options compared
Variants of `extract_text` after the unchanged `dedupe_chars(tolerance=1.5)`:
`x_tolerance` 3 (default), 2, 1.5 and 1; `x_tolerance_ratio` 0.25, 0.2 and 0.15 (gap relative to font size).
`extract_words` + join was not measured separately: it uses the same `x_tolerance` rule, so it gives the
same word boundaries.

**Metric 1: glued words.** Alphabetic tokens (regex `[A-Za-z]+`) of 18 or more letters per 1,000 tokens.

| PDF | default (3) | **x_tol 2** | x_tol 1.5 | x_tol 1 | ratio 0.25 | ratio 0.2 | ratio 0.15 |
|---|---|---|---|---|---|---|---|
| AAPL_FY2026_10K | 0.1 | **0.1** | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 |
| AMD_FY2025_annual_report | 1.3 | **0.0** | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| INTC_FY2025_annual_report | 0.1 | **0.1** | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 |
| MSFT_FY2026_8K_segment_recast | 0.0 | **0.0** | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| MSFT_FY2026_annual_report | 65.2 | **0.1** | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 |
| NVDA_FY2026_annual_report | 0.3 | **0.3** | 0.3 | 0.3 | 0.3 | 0.3 | 0.3 |

Every variant fixes MSFT, and none raises the metric for another PDF. So metric 1 alone cannot choose.

**Metric 2: words split in the middle.** A smaller tolerance only adds spaces; the characters stay the same.
So every new word boundary can be listed and checked against the default output:

| PDF | new boundaries with x_tol 2 | what they are |
|---|---|---|
| MSFT annual report | 2,149 | glued words separated (`Net income`, `Accounts payable`); all short pieces are real words (`so`, `us`, `AI`, `He`) |
| AMD | 566 | 403 dot leaders in the table of contents (`. . . .`), 163 glued table labels separated (`Balance, beginning of period`, `ITEM 1A.`) |
| NVDA | 9 | bullet character separated from its word (`• Determining`); 2 lines of unmapped glyphs (`(cid:..)`) |
| INTC | 1 | heading `rtA Foundry` → `rt A Foundry` (harmless) |
| AAPL, MSFT 8-K | 0 | text unchanged |

Smaller tolerances split real words in the middle, the same narrow double-letter problem as in the
fake-bold fix:
- `x_tolerance` 1.5 and 1: `Final y`, `Additional y`, `Historical y`, `material y` (Intel, 34–36 new splits),
  plus `col aboration`, `material y` (AMD, at 1).
- `x_tolerance_ratio` 0.25: `Unal ocated` (Intel, 3×), and it still leaves `U.S.state` and `onAccounting` glued (AMD).

## Decision
`extract_text(x_tolerance=2)`. It is the only variant measured that fixes the MSFT report
(65.2 → 0.1 glued words per 1,000 tokens) without splitting any word in the middle on the six PDFs.
Margin: real word gaps go down to 2.2 pt, gaps inside words up to about 1.5 pt (Intel `ll`).

## Limitation
A future PDF with word gaps under 2 pt (very small fonts) would still glue words. The metric 1 check
(18+ letter tokens per 1,000) should be re-run on each new PDF source.

## Test
`test_pdf_tight_word_gaps_keep_spaces` with `tests/fixtures/msft_word_spacing.pdf`: real text from the MSFT
report ("Microsoft is uniquely positioned to do this.", "(In millions)"). Each word is placed separately with
the measured gaps (2.8 pt at 10 pt, 2.2 pt at 8 pt) and no space characters. Fails with the default, passes
with `x_tolerance=2`.

## Re-ingest
Re-ingested 11 Dec 2026 (all six PDFs, `python scripts/reingest_pdfs.py`). The text changed for the MSFT
annual report, AMD, NVDA and INTC; AAPL and the MSFT 8-K recast gave identical text. After the re-ingest,
"Microsoftisuniquely" no longer appears in any chunk.
