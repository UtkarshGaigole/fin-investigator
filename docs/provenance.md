# Dataset Provenance Record

Machine-readable record: `data/raw/manifest.jsonl` (one line per file: source URL, SHA-256,
size, download time, company, form, accession number, filing date, period, licence note).

## Sources
| Source | What | Format | Access / licence | Verified |
|---|---|---|---|---|
| SEC EDGAR Archives (www.sec.gov/Archives) | 10-K, 10-Q primary documents; EX-99.1 earnings press releases from Item 2.02 8-Ks | HTML (inline XBRL) | Public SEC filings; free access subject to SEC fair-access policy (declared User-Agent, rate limit) | Access policy checked 2026-12-09 |
| SEC data.sec.gov APIs | submissions history; XBRL companyfacts | JSON | Same as above; no API key | Checked 2026-12-09 |
| PDF source (to choose today) | 2–3 annual-report PDFs of corpus companies | PDF | FinanceBench repo PDFs are CC-BY-NC-4.0 (non-commercial; fits academic use), OR company investor-relations PDF used locally, not redistributed | TO VERIFY by user |

## Scope (frozen as corpus v1 on: ____ )
- Companies: Apple (CIK 320193), Microsoft (789019), NVIDIA (1045810), Intel (50863), AMD (2488)
- Per company: 2 most recent 10-K, 2 most recent 10-Q, 4 most recent results 8-Ks (EX-99.1), XBRL companyfacts
- Selection rule is in `config/config.yaml`; the date of the download run defines "most recent".

## Why this corpus can demonstrate the requirements
- Different fiscal year ends (Apple Sep, Microsoft Jun, NVIDIA late Jan, Intel/AMD Dec) → period confounds.
- Segment vs consolidated reporting and GAAP vs non-GAAP figures → scope and terminology confounds.
- Same numbers reported in press release, 10-Q/10-K and XBRL → natural near-duplicates and cross-checks.
- XBRL values of the same concept/period reported in different filings → restatement candidates (genuine conflicts).
- Filings name suppliers, customers and competitors of each other → relationship queries.

## Known limitations and biases
- 5 large US technology companies only; findings do not generalise to other sectors or smaller firms.
- Audited filings rarely contradict themselves; part of the contradiction test set will be synthetic and is labelled as such.
- Company-authored text presents the company favourably (no independent viewpoint).
- XBRL companyfacts only include standard-taxonomy concepts; company-specific extensions are missing.
- No personal data beyond executives' names published in public filings.
