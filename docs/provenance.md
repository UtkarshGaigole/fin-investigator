# Dataset Provenance Record

Machine-readable record: `data/raw/manifest.jsonl` (one line per file: source URL, SHA-256,
size, download time, company, form, accession number, filing date, period, licence note).

## Sources
| Source | What | Format | Access / licence | Verified |
|---|---|---|---|---|
| SEC EDGAR Archives (www.sec.gov/Archives) | 10-K, 10-Q primary documents; EX-99.1 earnings press releases from Item 2.02 8-Ks | HTML (inline XBRL) | Public SEC filings; free access subject to SEC fair-access policy (declared User-Agent, rate limit) | Access policy checked 2026-12-09 |
| SEC data.sec.gov APIs | submissions history; XBRL companyfacts | JSON | Same as above; no API key | Checked 2026-12-09 |
| Company investor-relations websites + SEC EDGAR (one file) | 6 annual-report PDFs, all downloaded on **10 Dec 2026**, saved in `data/raw/pdf/`: (1) `AMD_FY2025_annual_report.pdf` from ir.amd.com (AMD investor relations); (2) `NVDA_FY2026_annual_report.pdf` from s201.q4cdn.com (file host of investor.nvidia.com); (3) `INTC_FY2025_annual_report.pdf` from d1io3yog0oux5.cloudfront.net (file host of intc.com); (4) `AAPL_FY2026_10K.pdf` from s2.q4cdn.com (file host of investor.apple.com); (5) `MSFT_FY2026_annual_report.pdf` from www.sec.gov (EDGAR, form ARS; same report as on microsoft.com, whose site blocks scripts); (6) `MSFT_FY2026_8K_segment_recast.pdf` from microsoft.gcs-web.com (Microsoft investor relations; saved by hand in a web browser). Full URLs in the table "PDF sources" below; URL, SHA-256 and download time of each file in `data/raw/manifest.jsonl` | PDF | Company-published documents, freely downloadable; used locally for academic research and **not redistributed** in this repo | All 6 URLs opened and checked 2026-12-10; each file checked to start with a PDF header |

## How to reproduce the corpus
1. Set a contact for SEC fair access (required; never committed to git):
   `export SEC_USER_AGENT="Your Name you@mail.com"` (Windows PowerShell: `$env:SEC_USER_AGENT = "Your Name you@mail.com"`).
2. `python scripts/download_corpus.py` downloads the SEC filings and XBRL companyfacts with the selection rule in
   `config/config.yaml` (plus `extra_filings`: the AMD 10-K/A) and writes one manifest line per file.
3. `python scripts/download_pdfs.py` downloads the PDFs (one manual download, see below).
4. Compare the SHA-256 values with `data/raw/manifest.jsonl`. Because the rule takes the "most recent" filings, a
   download on a later date selects newer filings. The manifest lists the accession number of every file in the
   frozen corpus, so the same filings can be identified and fetched from EDGAR.

## PDF sources (third format, requirement A1)
The PDFs are not stored in this repository. To get them, run from the project root:

    python scripts/download_pdfs.py

The script reads the list `pdf_sources` in `config/config.yaml`, saves each file to `data/raw/pdf/`,
checks that it really is a PDF, and adds one line per file to `data/raw/manifest.jsonl`
(direct URL, landing page, SHA-256, size, download time). Compare your SHA-256 with the manifest
to confirm you have the same file. If a direct URL stops working, open the landing page,
download the file by hand, save it under the file name below and re-run the script.
One file (marked **Manual download** below) must always be downloaded this way: the script
prints its link and the file name to use.

| File (`data/raw/pdf/`) | Company | Covers | What it is | Direct URL | Landing page |
|---|---|---|---|---|---|
| MSFT_FY2026_annual_report.pdf | Microsoft | FY2026, ended 30 Jun 2026 | Annual report: shareholder letter (14 Oct 2026) + 10-K excerpts. Filed on EDGAR as form ARS on 21 Oct 2026, accession 0001193125-26-427876. The same report is on microsoft.com, but that site blocks scripts | [link](https://www.sec.gov/Archives/edgar/data/789019/000119312526427876/d62902dars.pdf) | [EDGAR filing folder](https://www.sec.gov/Archives/edgar/data/789019/000119312526427876/); also [Microsoft 2026 Annual Report download center](https://www.microsoft.com/investor/reports/ar26/download-center/) |
| MSFT_FY2026_8K_segment_recast.pdf | Microsoft | FY2024–FY2026 | 8-K (Item 8.01, filed 28 Oct 2026) recasting the FY2026 10-K to the new FY2027 segments; states it is not a restatement. Accession 0001193125-26-436149. **Manual download:** the link works in a web browser but returns 403 to scripts, and EDGAR has this 8-K only as HTML | [link](https://microsoft.gcs-web.com/static-files/301b2d04-2f06-4c87-9a1a-d4c5b88f7d3c) | [EDGAR filing folder (HTML version)](https://www.sec.gov/Archives/edgar/data/789019/000119312526436149/) |
| AMD_FY2025_annual_report.pdf | AMD | FY2025, ended 27 Dec 2025 | Annual report: shareholder letter + 10-K (contains the corrected Client wording of the 10-K/A). Accession 0001193125-26-129106 | [link](https://ir.amd.com/financial-information/sec-filings/content/0001193125-26-129106/0001193125-26-129106.pdf) | [AMD investor relations](https://ir.amd.com/) |
| NVDA_FY2026_annual_report.pdf | NVIDIA | FY2026, ended 25 Jan 2026 | Annual review (shareholder letter) + notice of meeting + proxy statement + 10-K | [link](https://s201.q4cdn.com/141608511/files/doc_financials/2026/ar/2026-Annual-Report-Web.pdf) | [NVIDIA investor relations](https://investor.nvidia.com/) |
| INTC_FY2025_annual_report.pdf | Intel | FY2025, ended 27 Dec 2025 | Annual report (about 35 MB) | [link](https://d1io3yog0oux5.cloudfront.net/_a84879c1f29e30dc2eb3f84c153c7601/intel/db/888/9250/file/2025+annual+report+final.pdf) | [Intel Q4 2025 earnings page, "2025 Annual Report"](https://www.intc.com/news-events/ir-calendar/detail/20260122-q4-2025-intel-corporation-earnings-conference-call) |
| AAPL_FY2026_10K.pdf | Apple | FY2026, ended 26 Sep 2026 | PDF copy of the 10-K as filed (Apple publishes no separate glossy annual report) | [link](https://s2.q4cdn.com/470004039/files/doc_earnings/2026/q4/filing/10K-Q4-2026-as-filed.pdf) | [Apple investor relations](https://investor.apple.com/) |

Notes for evaluation:
- Most of these PDFs contain a 10-K that is also in the corpus as HTML. They are kept on purpose
  as **natural near-duplicates** (requirement A3) and are stored as separate documents with
  `file_format = pdf`.
- AMD filed a 10-K/A (accession 0000002488-26-000021, 4 Feb 2026) because the original 10-K
  (0000002488-26-000018) transposed two percentages in the Client revenue explanation
  (unit-shipment growth vs average-selling-price growth). The annual-report PDF has the corrected
  version. This is a real, documented correction usable as a genuine-conflict example (requirement E).
- Numbers for evaluation are taken from HTML/XBRL; PDF text is used as a source type and for prose.

## Scope (frozen as corpus v1 on: 2026-12-10; one extra filing added 2026-12-12)
- Companies: Apple (CIK 320193), Microsoft (789019), NVIDIA (1045810), Intel (50863), AMD (2488)
- Per company: 2 most recent 10-K, 4 most recent 10-Q, 4 most recent results 8-Ks (EX-99.1), XBRL companyfacts
- Download run: 2026-12-10 (`downloaded_at` in `data/raw/manifest.jsonl`; newest filing 2026-12-09). One filing outside the rule was added on 2026-12-12 through `extra_filings` in the config: the AMD 10-K/A (0000002488-26-000021), last document ingested into `data/processed/investigator.db` (2026-12-12 07:53).
- Selection rule is in `config/config.yaml`; the date of the download run defines "most recent".

## Corpus contents (final store, 13 Dec 2026)
Counts read from `data/processed/investigator.db`. Periods are the documents' `period_of_report` (for 8-Ks: the
report date).

| Company | 10-K | 10-Q | 8-K (EX-99.1) | PDF | XBRL JSON | Total | Text periods covered |
|---|---|---|---|---|---|---|---|
| Apple | 2 | 4 | 4 | 1 | 1 | 12 | FY2025 10-K (2025-09-27) to 8-K of 2026-11-02 |
| Microsoft | 2 | 4 | 4 | 2 | 1 | 13 | FY2025 10-K (2025-06-30) to 10-Q of 2026-09-30 / 8-K of 2026-10-28 |
| NVIDIA | 2 | 4 | 4 | 1 | 1 | 12 | FY2025 10-K (2025-01-26) to 8-K of 2026-11-17 |
| Intel | 2 | 4 | 4 | 1 | 1 | 12 | FY2024 10-K (2024-12-28) to 10-Q of 2026-09-26 / 8-K of 2026-10-29 |
| AMD | 2 + 1 10-K/A | 4 | 4 | 1 | 1 | 13 | FY2024 10-K (2024-12-28) to 8-K of 2026-11-03 |
| **Total** | **11** | **20** | **20** | **6** | **5** | **62** | periods 2024-12-28 to 2026-11-17; filing dates 2025-01-31 to 2026-12-09 |

- Text chunks: **7,772** (250 words, 50 overlap). XBRL facts: **139,104**.
- The XBRL companyfacts files contain every fact each company has filed in XBRL, so the numeric data reach further
  back than the text documents.
- Microsoft's two PDFs are the FY2026 annual report and the 8-K segment recast.

## Derived data in this repository (not raw data)
These files are derived from the corpus and are committed. They contain short quotes from the filings (evidence
locators), not whole documents.

| File | What | How it was made |
|---|---|---|
| `eval/queries.csv` | 50 evaluation questions with reference answers and evidence | drafted by AI, every reference answer verified by the author (`eval/README.md`) |
| `eval/pooled_judgments.csv` | 225 relevance judgments | drafted by AI; 136 verified by the author |
| `eval/contradiction_pairs_draft.csv` | 46 statement pairs | 38 real pairs quoted from filings (all verified by the author); **8 synthetic pairs** written by AI and marked `synthetic = yes` |
| `train/query_types.csv` | 420 training questions for the question-type classifier | drafted by AI from randomly sampled passages; leak-checked against the evaluation set; 70 labels checked by the author |
| `eval/relations_sample.csv`, `eval/verifier_claims.csv`, `eval/answer_human.csv` | samples labelled by the author | system output + the author's labels |
| `eval/answers/` | generated answers of every run | output of the system (`eval/README.md` names the official run) |

Documents uploaded in the demo app are not part of the corpus; they are flagged `uploaded = 1` and can be removed.

## Why this corpus can demonstrate the requirements
- Different fiscal year ends (Apple Sep, Microsoft Jun, NVIDIA late Jan, Intel/AMD Dec) → period confounds.
- Segment vs consolidated reporting and GAAP vs non-GAAP figures → scope and terminology confounds.
- Same numbers reported in press release, 10-Q/10-K and XBRL → natural near-duplicates and cross-checks.
- XBRL values of the same concept/period reported in different filings → restatement candidates (genuine conflicts).
- Filings name suppliers, customers and competitors of each other → relationship queries.

## Known limitations and biases
- 5 large US technology companies only; findings do not generalise to other sectors or smaller firms.
- Audited filings rarely contradict themselves; 8 of the 46 contradiction pairs are therefore synthetic and labelled as such.
- Company-authored text presents the company favourably (no independent viewpoint).
- XBRL companyfacts only include standard-taxonomy concepts; company-specific extensions are missing.
- No personal data beyond executives' names published in public filings.
- "Most recent" depends on the download date (2026-12-10); a later download selects newer filings.
- Only 6 PDFs, and most of them contain a 10-K that is also in the corpus as HTML (kept on purpose as near-duplicates).
- Extraction limits: Intel's filings have no Item headings in the body, so most Intel chunks have no section; PDF
  tables lose their column structure; table headers can fall into the previous chunk (`docs/adr/ADR-004`).
- Metadata: Microsoft's 8-K segment recast PDF is stored with the form type "annual report PDF" (the type given to all
  PDFs); its accession and content are correct.
- All derived evaluation and training data were drafted by AI and checked by one person (see above).