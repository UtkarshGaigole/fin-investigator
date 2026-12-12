# Contradiction pairs: review sheet

AI-drafted pairs from `eval/contradiction_pairs_draft.csv`: 46 pairs, 38 real, 8 synthetic.

**How to check a pair:** open the link, press Ctrl+F and paste the "Search for" words (for a table row: search the row label, the number is in that row), compare the quote, company, period and scope, then decide the label. Tick `- [x] checked` when the pair is right. If the label is wrong, add a line `Correct label: <label>` anywhere in the pair's section, and tick it too. Then run `python scripts/apply_contradiction_review.py`.

**Label order** (the first that applies wins): entity (different company) → period (different period) → scope (consolidated vs a segment or region, or two different parts) → terminology (the same metric under a different name or basis, such as GAAP vs non-GAAP or a renamed line, where the values differ beyond rounding) → rounding (same figure, different precision) → recast (later filing restates it) → genuine (a real conflict) → none (no conflict). Different metrics (e.g. operating income vs net income) → none. Same value at different precision → rounding, even if the names differ.

**Pairs per label:** entity 5, period 9, scope 8, terminology 3, rounding 8, recast 2, genuine 9, none 2

## c18 — gold label: entity   (real)

**Statement A**
> Revenue was $92.3 billion and increased 19%
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: consolidated
- Document: Microsoft press release, Q1 FY2027 results (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436122/msft-ex99_1.htm)  ·  Section: not recorded
- Search for: "Revenue was $92.3 billion and increased 19%"

**Statement B**
> Revenue was $115.8 billion, up 103% from a year ago and up 20% sequentially.
- Company: NVIDIA (NVDA) · Period: Q3 FY2027 · Scope: consolidated
- Document: NVIDIA 10-Q for the quarter ended October 25, 2026 (filed 2026-12-09)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000101/nvda-20261025.htm)  ·  Section: Item 2. Management’s Discussion and Analysis of Financial Condition and Results of Operations
- Search for: "Revenue was $115.8 billion, up 103% from"

**Why this label:** Different companies (MSFT vs NVDA), so the figures describe different things.

- [x] checked

## c19 — gold label: entity   (real)

**Statement A**
> For the full year 2025, AMD reported record revenue of $34.6 billion
- Company: AMD (AMD) · Period: FY2025 · Scope: consolidated
- Document: AMD press release, FY2025 results (filed 2026-02-03)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/2488/000000248826000014/q42025991.htm)  ·  Section: not recorded
- Search for: "For the full year 2025, AMD reported"

**Statement B**
> Full-year revenue was $52.9 billion, flat YoY.
- Company: Intel (INTC) · Period: FY2025 · Scope: consolidated
- Document: Intel press release, FY2025 results (filed 2026-01-22)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/50863/000005086326000009/q425earningsrelease.htm)  ·  Section: not recorded
- Search for: "Full-year revenue was $52.9 billion, flat YoY"

**Why this label:** Different companies (AMD vs INTC), so the figures describe different things.

- [x] checked

## c20 — gold label: entity   (real)

**Statement A**
> Data Center net revenue of $12.6 billion increased by 94% compared to $6.5 billion in 2023
- Company: AMD (AMD) · Period: FY2024 · Scope: Data Center
- Document: AMD 10-K for the fiscal year ended December 28, 2024 (filed 2025-02-05)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/2488/000000248825000012/amd-20241228.htm)  ·  Section: ITEM 7. MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS
- Search for: "Data Center net revenue of $12.6 billion"

**Statement B**
> Data Center revenue was $51.2 billion, up 66% from a year ago and up 25% sequentially
- Company: NVIDIA (NVDA) · Period: Q3 FY2026 · Scope: Data Center
- Document: NVIDIA 10-Q for the quarter ended October 26, 2025 (filed 2025-11-19)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000230/nvda-20251026.htm)  ·  Section: Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations
- Search for: "Data Center revenue was $51.2 billion, up"

**Why this label:** Different companies (AMD vs NVDA), so the figures describe different things.

- [x] checked

## c21 — gold label: entity   (real)

**Statement A**
> Gaming net revenue of $2.6 billion decreased by 58% compared to $6.2 billion in 2023.
- Company: AMD (AMD) · Period: FY2024 · Scope: Gaming
- Document: AMD 10-K for the fiscal year ended December 28, 2024 (filed 2025-02-05)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/2488/000000248825000012/amd-20241228.htm)  ·  Section: ITEM 7. MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS
- Search for: "Gaming net revenue of $2.6 billion decreased"

**Statement B**
> 2024 revenue was $53.1 billion, down $1.1 billion, or 2%, from 2023
- Company: Intel (INTC) · Period: FY2024 · Scope: consolidated
- Document: Intel 10-K for the fiscal year ended December 28, 2024 (filed 2025-01-31)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/50863/000005086325000009/intc-20241228.htm)  ·  Section: not recorded
- Search for: "2024 revenue was $53.1 billion, down $1.1"

**Why this label:** Different companies (AMD vs INTC), so the figures describe different things.

- [x] checked

## c22 — gold label: entity   (real)

**Statement A**
> Second-quarter revenue was $16.1 billion, up 25% year-over-year (YoY).
- Company: Intel (INTC) · Period: Q2 FY2026 · Scope: consolidated
- Document: Intel press release, Q2 FY2026 results (filed 2026-07-23)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/50863/000005086326000155/q226earningsrelease.htm)  ·  Section: not recorded
- Search for: "Second-quarter revenue was $16.1 billion, up 25%"

**Statement B**
> The Company posted quarterly revenue of $109.4 billion, up 16 percent year over year.
- Company: Apple (AAPL) · Period: Q3 FY2026 · Scope: consolidated
- Document: Apple press release, Q3 FY2026 results (filed 2026-07-30)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/320193/000032019326000018/a8-kex991q3202606272026.htm)  ·  Section: not recorded
- Search for: "quarterly revenue of $109.4 billion, up 16"

**Why this label:** Different companies (INTC vs AAPL), so the figures describe different things.

- [x] checked

## c09 — gold label: period   (real)

**Statement A**
> Revenue was $90.0 billion and increased 18% (up 17% in constant currency)
- Company: Microsoft (MSFT) · Period: Q4 FY2026 · Scope: consolidated
- Document: Microsoft press release, Q4 FY2026 results (filed 2026-07-29)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526323632/msft-ex99_1.htm)  ·  Section: not recorded
- Search for: "Revenue was $90.0 billion and increased 18%"

**Statement B**
> Revenue was $92.3 billion and increased 19%
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: consolidated
- Document: Microsoft press release, Q1 FY2027 results (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436122/msft-ex99_1.htm)  ·  Section: not recorded
- Search for: "Revenue was $92.3 billion and increased 19%"

**Why this label:** Same company, different periods (Q4 FY2026 vs Q1 FY2027).

- [x] checked

## c10 — gold label: period   (real)

**Statement A**
> Operating income was $40.6 billion and increased 18%
- Company: Microsoft (MSFT) · Period: Q4 FY2026 · Scope: consolidated
- Document: Microsoft press release, Q4 FY2026 results (filed 2026-07-29)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526323632/msft-ex99_1.htm)  ·  Section: not recorded
- Search for: "Operating income was $40.6 billion and increased 18%"

**Statement B**
> Operating income was $45.9 billion and increased 21%
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: consolidated
- Document: Microsoft press release, Q1 FY2027 results (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436122/msft-ex99_1.htm)  ·  Section: not recorded
- Search for: "Operating income was $45.9 billion and increased 21%"

**Why this label:** Same company, different periods (Q4 FY2026 vs Q1 FY2027).

- [x] checked

## c11 — gold label: period   (real)

**Statement A**
> Net income was $35.8 billion and increased 31% on a GAAP basis
- Company: Microsoft (MSFT) · Period: Q4 FY2026 · Scope: consolidated
- Document: Microsoft press release, Q4 FY2026 results (filed 2026-07-29)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526323632/msft-ex99_1.htm)  ·  Section: not recorded
- Search for: "Net income was $35.8 billion and increased"

**Statement B**
> Net income was $36.6 billion and increased 32% on a GAAP basis
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: consolidated
- Document: Microsoft press release, Q1 FY2027 results (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436122/msft-ex99_1.htm)  ·  Section: not recorded
- Search for: "Net income was $36.6 billion and increased"

**Why this label:** Same company, different periods (Q4 FY2026 vs Q1 FY2027).

- [x] checked

## c12 — gold label: period   (real)

**Statement A**
> Microsoft Cloud revenue of $59.3 billion, up 27% year-over-year
- Company: Microsoft (MSFT) · Period: Q4 FY2026 · Scope: Microsoft Cloud
- Document: Microsoft press release, Q4 FY2026 results (filed 2026-07-29)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526323632/msft-ex99_1.htm)  ·  Section: not recorded
- Search for: "Microsoft Cloud revenue of $59.3 billion, up"

**Statement B**
> Microsoft Cloud revenue of $63.9 billion, with growth accelerating to 30%
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: Microsoft Cloud
- Document: Microsoft press release, Q1 FY2027 results (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436122/msft-ex99_1.htm)  ·  Section: not recorded
- Search for: "Microsoft Cloud revenue of $63.9 billion, with"

**Why this label:** Same company, different periods (Q4 FY2026 vs Q1 FY2027).

- [x] checked

## c13 — gold label: period   (real)

**Statement A**
> The Company posted quarterly revenue of $109.4 billion, up 16 percent year over year.
- Company: Apple (AAPL) · Period: Q3 FY2026 · Scope: consolidated
- Document: Apple press release, Q3 FY2026 results (filed 2026-07-30)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/320193/000032019326000018/a8-kex991q3202606272026.htm)  ·  Section: not recorded
- Search for: "quarterly revenue of $109.4 billion, up 16"

**Statement B**
> The Company posted quarterly revenue of $114.5 billion, up 12 percent year over year.
- Company: Apple (AAPL) · Period: Q4 FY2026 · Scope: consolidated
- Document: Apple press release, Q4 FY2026 results (filed 2026-11-02)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm)  ·  Section: not recorded
- Search for: "quarterly revenue of $114.5 billion, up 12"

**Why this label:** Same company, different periods (Q3 FY2026 vs Q4 FY2026).

- [x] checked

## c14 — gold label: period   (real)

**Statement A**
> The Company posted quarterly revenue of $143.8 billion, up 16 percent year over year.
- Company: Apple (AAPL) · Period: Q1 FY2026 · Scope: consolidated
- Document: Apple press release, Q1 FY2026 results (filed 2026-01-29)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/320193/000032019326000005/a8-kex991q1202612272025.htm)  ·  Section: not recorded
- Search for: "quarterly revenue of $143.8 billion, up 16"

**Statement B**
> The Company posted quarterly revenue of $111.2 billion, up 17 percent year over year.
- Company: Apple (AAPL) · Period: Q2 FY2026 · Scope: consolidated
- Document: Apple press release, Q2 FY2026 results (filed 2026-04-30)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/320193/000032019326000011/a8-kex991q2202603282026.htm)  ·  Section: not recorded
- Search for: "quarterly revenue of $111.2 billion, up 17"

**Why this label:** Same company, different periods (Q1 FY2026 vs Q2 FY2026).

- [x] checked

## c15 — gold label: period   (real)

**Statement A**
> Total net sales | $416,161 | 6% | $391,035
- Company: Apple (AAPL) · Period: FY2025 · Scope: consolidated
- Document: Apple 10-K for the fiscal year ended September 27, 2025 (filed 2025-10-31)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/aapl-20250927.htm)  ·  Section: Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations
- Search for: "Total net sales 416,161"

**Statement B**
> Total net sales | $478,834 | 15% | $416,161
- Company: Apple (AAPL) · Period: FY2026 · Scope: consolidated
- Document: Apple 10-K for the fiscal year ended September 26, 2026 (filed 2026-11-03)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm)  ·  Section: Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations
- Search for: "Total net sales 478,834"

**Why this label:** Same company, different periods (FY2025 vs FY2026).

- [x] checked

## c16 — gold label: period   (real)

**Statement A**
> Revenue was $57.0 billion, up 62% from a year ago and up 22% sequentially.
- Company: NVIDIA (NVDA) · Period: Q3 FY2026 · Scope: consolidated
- Document: NVIDIA 10-Q for the quarter ended October 26, 2025 (filed 2025-11-19)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000230/nvda-20251026.htm)  ·  Section: Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations
- Search for: "Revenue was $57.0 billion, up 62% from"

**Statement B**
> Revenue was $81.6 billion, up 85% from a year ago and up 20% sequentially.
- Company: NVIDIA (NVDA) · Period: Q1 FY2027 · Scope: consolidated
- Document: NVIDIA 10-Q for the quarter ended April 26, 2026 (filed 2026-05-20)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000052/nvda-20260426.htm)  ·  Section: Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations
- Search for: "Revenue was $81.6 billion, up 85% from"

**Why this label:** Same company, different periods (Q3 FY2026 vs Q1 FY2027).

- [x] checked

## c17 — gold label: period   (real)

**Statement A**
> Fourth-quarter revenue was $13.7 billion, down 4% year-over-year (YoY).
- Company: Intel (INTC) · Period: Q4 FY2025 · Scope: consolidated
- Document: Intel press release, Q4 FY2025 results (filed 2026-01-22)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/50863/000005086326000009/q425earningsrelease.htm)  ·  Section: not recorded
- Search for: "Fourth-quarter revenue was $13.7 billion, down 4%"

**Statement B**
> First-quarter revenue was $13.6 billion, up 7% year-over-year (YoY).
- Company: Intel (INTC) · Period: Q1 FY2026 · Scope: consolidated
- Document: Intel press release, Q1 FY2026 results (filed 2026-04-23)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/50863/000005086326000077/q126earningsrelease.htm)  ·  Section: not recorded
- Search for: "First-quarter revenue was $13.6 billion, up 7%"

**Why this label:** Same company, different periods (Q4 FY2025 vs Q1 FY2026).

- [x] checked

## c23 — gold label: scope   (real)

**Statement A**
> Revenue was $92.3 billion and increased 19%
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: consolidated
- Document: Microsoft press release, Q1 FY2027 results (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436122/msft-ex99_1.htm)  ·  Section: not recorded
- Search for: "Revenue was $92.3 billion and increased 19%"

**Statement B**
> Microsoft Cloud revenue of $63.9 billion, with growth accelerating to 30%
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: Microsoft Cloud
- Document: Microsoft press release, Q1 FY2027 results (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436122/msft-ex99_1.htm)  ·  Section: not recorded
- Search for: "Microsoft Cloud revenue of $63.9 billion, with"

**Why this label:** Same company and period, but A covers consolidated and B covers Microsoft Cloud.

- [x] checked

## c24 — gold label: scope   (real)

**Statement A**
> Revenue was $57.0 billion, up 62% from a year ago and up 22% sequentially.
- Company: NVIDIA (NVDA) · Period: Q3 FY2026 · Scope: consolidated
- Document: NVIDIA 10-Q for the quarter ended October 26, 2025 (filed 2025-11-19)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000230/nvda-20251026.htm)  ·  Section: Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations
- Search for: "Revenue was $57.0 billion, up 62% from"

**Statement B**
> Data Center revenue was $51.2 billion, up 66% from a year ago and up 25% sequentially
- Company: NVIDIA (NVDA) · Period: Q3 FY2026 · Scope: Data Center
- Document: NVIDIA 10-Q for the quarter ended October 26, 2025 (filed 2025-11-19)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000230/nvda-20251026.htm)  ·  Section: Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations
- Search for: "Data Center revenue was $51.2 billion, up"

**Why this label:** Same company and period, but A covers consolidated and B covers Data Center.

- [x] checked

## c25 — gold label: scope   (real)

**Statement A**
> Data Center revenue was $51.2 billion, up 66% from a year ago and up 25% sequentially
- Company: NVIDIA (NVDA) · Period: Q3 FY2026 · Scope: Data Center
- Document: NVIDIA 10-Q for the quarter ended October 26, 2025 (filed 2025-11-19)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000230/nvda-20251026.htm)  ·  Section: Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations
- Search for: "Data Center revenue was $51.2 billion, up"

**Statement B**
> Data Center compute revenue was $43.0 billion, up 56% from a year ago and up 27% sequentially.
- Company: NVIDIA (NVDA) · Period: Q3 FY2026 · Scope: Data Center compute
- Document: NVIDIA 10-Q for the quarter ended October 26, 2025 (filed 2025-11-19)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000230/nvda-20251026.htm)  ·  Section: Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations
- Search for: "Data Center compute revenue was $43.0 billion"

**Why this label:** Same company and period, but A covers Data Center and B covers Data Center compute.

- [x] checked

## c27 — gold label: scope   (real)

**Statement A**
> Greater China | 82,378 | 28% | 64,377
- Company: Apple (AAPL) · Period: FY2026 · Scope: Greater China
- Document: Apple 10-K for the fiscal year ended September 26, 2026 (filed 2026-11-03)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm)  ·  Section: Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations
- Search for: "Greater China 82,378"

**Statement B**
> Total net sales | $478,834 | 15% | $416,161
- Company: Apple (AAPL) · Period: FY2026 · Scope: consolidated
- Document: Apple 10-K for the fiscal year ended September 26, 2026 (filed 2026-11-03)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm)  ·  Section: Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations
- Search for: "Total net sales 478,834"

**Why this label:** Same company and period, but A covers Greater China and B covers consolidated.

- [x] checked

## c28 — gold label: scope   (real)

**Statement A**
> Devices and Consumer Revenue | $15,484 | $16,001
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: Devices and Consumer
- Document: Microsoft 10-Q for the quarter ended September 30, 2026 (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm)  ·  Section: Item 1
- Search for: "Devices and Consumer Revenue 15,484"

**Statement B**
> Total revenue | 92,279 | 77,673
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: consolidated
- Document: Microsoft 10-Q for the quarter ended September 30, 2026 (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm)  ·  Section: not recorded
- Search for: "Total revenue 92,279"

**Why this label:** Same company and period, but A covers Devices and Consumer and B covers consolidated.

- [x] checked

## c29 — gold label: scope   (real)

**Statement A**
> Operating income/(loss) | $21,701 | $13,443 | $7,406 | $3,004 | $4,182
- Company: Apple (AAPL) · Period: Q3 FY2026 · Scope: Americas
- Document: Apple 10-Q for the quarter ended June 27, 2026 (filed 2026-07-31)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/320193/000032019326000020/aapl-20260627.htm)  ·  Section: Item 1. Financial Statements
- Search for: "Operating income/(loss) 21,701"

**Statement B**
> Operating income | 35,695 | 28,202 | 122,432
- Company: Apple (AAPL) · Period: Q3 FY2026 · Scope: consolidated
- Document: Apple 10-Q for the quarter ended June 27, 2026 (filed 2026-07-31)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/320193/000032019326000020/aapl-20260627.htm)  ·  Section: Part II
- Search for: "Operating income 35,695"

**Why this label:** Same company and period, but A covers Americas and B covers consolidated.

- [x] checked

## c30 — gold label: scope   (real)

**Statement A**
> Client | 10,640 | 7,054
- Company: AMD (AMD) · Period: FY2025 · Scope: Client
- Document: AMD 10-K for the fiscal year ended December 27, 2025 (filed 2026-02-04)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/2488/000000248826000018/amd-20251227.htm)  ·  Section: ITEM 7. MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS
- Search for: "Client 10,640"

**Statement B**
> Total net revenue | $34,639 | $25,785
- Company: AMD (AMD) · Period: FY2025 · Scope: consolidated
- Document: AMD 10-K for the fiscal year ended December 27, 2025 (filed 2026-02-04)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/2488/000000248826000018/amd-20251227.htm)  ·  Section: ITEM 7. MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS
- Search for: "Total net revenue 34,639"

**Why this label:** Same company and period, but A covers Client and B covers consolidated.

- [x] checked

## c31 — gold label: scope   (real)

**Statement A**
> Compute & Networking | Graphics | Total (In millions) Three Months Ended Oct 25, 2026 Revenue | $105,970
- Company: NVIDIA (NVDA) · Period: Q3 FY2027 · Scope: Compute & Networking
- Document: NVIDIA 10-Q for the quarter ended October 25, 2026 (filed 2026-12-09)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000101/nvda-20261025.htm)  ·  Section: Item 1. Financial Statements (Unaudited)
- Search for: "Revenue 105,970"

**Statement B**
> Revenue | $115,844 | $57,006
- Company: NVIDIA (NVDA) · Period: Q3 FY2027 · Scope: consolidated
- Document: NVIDIA 10-Q for the quarter ended October 25, 2026 (filed 2026-12-09)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000101/nvda-20261025.htm)  ·  Section: Part II. Other Information
- Search for: "Revenue 115,844"

**Why this label:** Same company and period, but A covers Compute & Networking and B covers consolidated.

- [x] checked

## c26 — gold label: none   (real)

**Statement A**
> Operating income was $45.9 billion and increased 21%
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: consolidated
- Document: Microsoft press release, Q1 FY2027 results (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436122/msft-ex99_1.htm)  ·  Section: not recorded
- Search for: "Operating income was $45.9 billion and increased 21%"

**Statement B**
> Net income was $36.6 billion and increased 32% on a GAAP basis
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: consolidated
- Document: Microsoft press release, Q1 FY2027 results (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436122/msft-ex99_1.htm)  ·  Section: not recorded
- Search for: "Net income was $36.6 billion and increased"

**Why this label:** Operating income and net income are different metrics, so there is no conflict. Corrected after evaluation (definition narrowed; see the AI usage log).

- [x] checked

## c45 — gold label: terminology   (real)

**Statement A**
> Gaming | 5,508 | 5,621
- Company: Microsoft (MSFT) · Period: Q1 FY2026 · Scope: consolidated
- Document: Microsoft 10-Q for the quarter ended September 30, 2025 (filed 2025-10-29)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312525256321/msft-20250930.htm)  ·  Section: Item 1
- Search for: "Gaming 5,508"

**Statement B**
> XBOX | 5,379 | 5,508
- Company: Microsoft (MSFT) · Period: Q1 FY2026 · Scope: consolidated
- Document: Microsoft 10-Q for the quarter ended September 30, 2026 (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm)  ·  Section: Item 1
- Search for: "XBOX 5,379"

**Why this label:** Same company, period and scope, but the statements use different names or definitions for the figure (renamed line, net sales vs revenue, GAAP vs non-GAAP).

- [ ] checked

## c46 — gold label: terminology   (real)

**Statement A**
> Net income was $36.6 billion and increased 32% on a GAAP basis
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: consolidated
- Document: Microsoft press release, Q1 FY2027 results (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436122/msft-ex99_1.htm)  ·  Section: not recorded
- Search for: "Net income was $36.6 billion and increased"

**Statement B**
> was $36.4 billion and increased 18% (up 19% in constant currency) on a non-GAAP basis
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: consolidated
- Document: Microsoft press release, Q1 FY2027 results (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436122/msft-ex99_1.htm)  ·  Section: not recorded
- Search for: "was $36.4 billion and increased 18% (up"

**Why this label:** Same company, period and scope, but the statements use different names or definitions for the figure (renamed line, net sales vs revenue, GAAP vs non-GAAP).

- [ ] checked

## c01 — gold label: rounding   (real)

**Statement A**
> Revenue was $92.3 billion and increased 19%
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: consolidated
- Document: Microsoft press release, Q1 FY2027 results (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436122/msft-ex99_1.htm)  ·  Section: not recorded
- Search for: "Revenue was $92.3 billion and increased 19%"

**Statement B**
> Total revenue | 92,279 | 77,673
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: consolidated
- Document: Microsoft 10-Q for the quarter ended September 30, 2026 (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm)  ·  Section: not recorded
- Search for: "Total revenue 92,279"

**Why this label:** The same figure shown at different precision: 92.300 vs 92.279 billion USD.

- [x] checked

## c02 — gold label: rounding   (real)

**Statement A**
> Operating income was $45.9 billion and increased 21%
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: consolidated
- Document: Microsoft press release, Q1 FY2027 results (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436122/msft-ex99_1.htm)  ·  Section: not recorded
- Search for: "Operating income was $45.9 billion and increased 21%"

**Statement B**
> Operating income | 45,915 | 37,961
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: consolidated
- Document: Microsoft 10-Q for the quarter ended September 30, 2026 (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm)  ·  Section: not recorded
- Search for: "Operating income 45,915"

**Why this label:** The same figure shown at different precision: 45.900 vs 45.915 billion USD.

- [x] checked

## c03 — gold label: rounding   (real)

**Statement A**
> Net income was $36.6 billion and increased 32% on a GAAP basis
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: consolidated
- Document: Microsoft press release, Q1 FY2027 results (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436122/msft-ex99_1.htm)  ·  Section: not recorded
- Search for: "Net income was $36.6 billion and increased"

**Statement B**
> Net income | $36,629 | $27,747
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: consolidated
- Document: Microsoft 10-Q for the quarter ended September 30, 2026 (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm)  ·  Section: not recorded
- Search for: "Net income 36,629"

**Why this label:** The same figure shown at different precision: 36.600 vs 36.629 billion USD.

- [x] checked

## c04 — gold label: rounding   (real)

**Statement A**
> all-time record revenue of $479 billion
- Company: Apple (AAPL) · Period: FY2026 · Scope: consolidated
- Document: Apple press release, FY2026 results (filed 2026-11-02)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm)  ·  Section: not recorded
- Search for: "all-time record revenue of $479 billion"

**Statement B**
> Total net sales | $478,834 | 15% | $416,161
- Company: Apple (AAPL) · Period: FY2026 · Scope: consolidated
- Document: Apple 10-K for the fiscal year ended September 26, 2026 (filed 2026-11-03)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm)  ·  Section: Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations
- Search for: "Total net sales 478,834"

**Why this label:** The same figure shown at different precision: 479.000 vs 478.834 billion USD.

- [x] checked

## c05 — gold label: rounding   (real)

**Statement A**
> The Company posted quarterly revenue of $109.4 billion, up 16 percent year over year.
- Company: Apple (AAPL) · Period: Q3 FY2026 · Scope: consolidated
- Document: Apple press release, Q3 FY2026 results (filed 2026-07-30)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/320193/000032019326000018/a8-kex991q3202606272026.htm)  ·  Section: not recorded
- Search for: "quarterly revenue of $109.4 billion, up 16"

**Statement B**
> Total net sales | 109,417 | 94,036 | 364,357
- Company: Apple (AAPL) · Period: Q3 FY2026 · Scope: consolidated
- Document: Apple 10-Q for the quarter ended June 27, 2026 (filed 2026-07-31)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/320193/000032019326000020/aapl-20260627.htm)  ·  Section: Part II
- Search for: "Total net sales 109,417"

**Why this label:** The same figure shown at different precision: 109.400 vs 109.417 billion USD.

- [x] checked

## c06 — gold label: rounding   (real)

**Statement A**
> Revenue was $115.8 billion, up 103% from a year ago and up 20% sequentially.
- Company: NVIDIA (NVDA) · Period: Q3 FY2027 · Scope: consolidated
- Document: NVIDIA 10-Q for the quarter ended October 25, 2026 (filed 2026-12-09)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000101/nvda-20261025.htm)  ·  Section: Item 2. Management’s Discussion and Analysis of Financial Condition and Results of Operations
- Search for: "Revenue was $115.8 billion, up 103% from"

**Statement B**
> Revenue | $115,844 | $57,006
- Company: NVIDIA (NVDA) · Period: Q3 FY2027 · Scope: consolidated
- Document: NVIDIA 10-Q for the quarter ended October 25, 2026 (filed 2026-12-09)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000101/nvda-20261025.htm)  ·  Section: Part II. Other Information
- Search for: "Revenue 115,844"

**Why this label:** The same figure shown at different precision: 115.800 vs 115.844 billion USD.

- [x] checked

## c07 — gold label: rounding   (real)

**Statement A**
> For the full year 2025, AMD reported record revenue of $34.6 billion
- Company: AMD (AMD) · Period: FY2025 · Scope: consolidated
- Document: AMD press release, FY2025 results (filed 2026-02-03)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/2488/000000248826000014/q42025991.htm)  ·  Section: not recorded
- Search for: "For the full year 2025, AMD reported"

**Statement B**
> Total net revenue | $34,639 | $25,785
- Company: AMD (AMD) · Period: FY2025 · Scope: consolidated
- Document: AMD 10-K for the fiscal year ended December 27, 2025 (filed 2026-02-04)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/2488/000000248826000018/amd-20251227.htm)  ·  Section: ITEM 7. MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS
- Search for: "Total net revenue 34,639"

**Why this label:** The same figure shown at different precision: 34.600 vs 34.639 billion USD.

- [x] checked

## c08 — gold label: rounding   (real)

**Statement A**
> Full-year revenue was $52.9 billion, flat YoY.
- Company: Intel (INTC) · Period: FY2025 · Scope: consolidated
- Document: Intel press release, FY2025 results (filed 2026-01-22)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/50863/000005086326000009/q425earningsrelease.htm)  ·  Section: not recorded
- Search for: "Full-year revenue was $52.9 billion, flat YoY"

**Statement B**
> Net revenue | $52,853 | 100.0%
- Company: Intel (INTC) · Period: FY2025 · Scope: consolidated
- Document: Intel 10-K for the fiscal year ended December 27, 2025 (filed 2026-01-23)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/50863/000005086326000011/intc-20251227.htm)  ·  Section: not recorded
- Search for: "Net revenue 52,853"

**Why this label:** The same figure shown at different precision: 52.900 vs 52.853 billion USD.

- [x] checked

## c32 — gold label: recast   (real)

**Statement A**
> Depreciation, amortization, and other | 34,153 | 22,287 | 13,861
- Company: Microsoft (MSFT) · Period: FY2025 · Scope: consolidated
- Document: Microsoft 10-K for the fiscal year ended June 30, 2025 (filed 2025-07-30)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000095017025100235/msft-20250630.htm)  ·  Section: Item 8
- Search for: "Depreciation, amortization, and other 34,153"

**Statement B**
> Depreciation, amortization, and other | 38,534 | 29,433 | 20,958
- Company: Microsoft (MSFT) · Period: FY2025 · Scope: consolidated
- Document: Microsoft 10-K for the fiscal year ended June 30, 2026 (filed 2026-07-29)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526323660/msft-20260630.htm)  ·  Section: Item 8
- Search for: "Depreciation, amortization, and other 38,534"

**Why this label:** The later filing shows a different figure for the same period and says it recast prior period amounts.

- [x] checked

## c33 — gold label: recast   (real)

**Statement A**
> Net recognized losses on investments and derivatives | 609 | 305 | 196
- Company: Microsoft (MSFT) · Period: FY2025 · Scope: consolidated
- Document: Microsoft 10-K for the fiscal year ended June 30, 2025 (filed 2025-07-30)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000095017025100235/msft-20250630.htm)  ·  Section: Item 8
- Search for: "Net recognized losses on investments and derivatives 609"

**Statement B**
> Net recognized losses (gains) on investments and derivatives | ( 11,047) | 5,329
- Company: Microsoft (MSFT) · Period: FY2025 · Scope: consolidated
- Document: Microsoft 10-K for the fiscal year ended June 30, 2026 (filed 2026-07-29)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526323660/msft-20260630.htm)  ·  Section: Item 8
- Search for: "Net recognized losses (gains) on investments and derivatives 11,047"

**Why this label:** The later filing shows a different figure for the same period and says it recast prior period amounts.

- [x] checked

## c34 — gold label: genuine   (real)

**Statement A**
> primarily driven by a 31% increase in unit shipments of processors and a 15% increase in average selling price of processors
- Company: AMD (AMD) · Period: FY2025 · Scope: consolidated
- Document: AMD 10-K for the fiscal year ended December 27, 2025 (filed 2026-02-04)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/2488/000000248826000018/amd-20251227.htm)  ·  Section: ITEM 7. MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS
- Search for: "primarily driven by a 31% increase in"

**Statement B**
> primarily driven by a 15% increase in unit shipments of processors and a 31% increase in average selling price of processors
- Company: AMD (AMD) · Period: FY2025 · Scope: consolidated
- Document: AMD 10-K/A (amendment) for the fiscal year ended December 27, 2025 (filed 2026-02-04)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/2488/000000248826000021/amd-20251227.htm)  ·  Section: not recorded
- Search for: "primarily driven by a 15% increase in"

**Why this label:** Same company, period and scope, and the two statements cannot both be true.

- [x] checked

## c37 — gold label: genuine   (SYNTHETIC)

**Statement A**
> Revenue was $92.3 billion and increased 19%
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: consolidated
- Document: Microsoft press release, Q1 FY2027 results (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436122/msft-ex99_1.htm)  ·  Section: not recorded
- Search for: "Revenue was $92.3 billion and increased 19%"

**Statement B** — SYNTHETIC (not in any filing)
> Revenue was $97.3 billion and increased 19%
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: consolidated
- Made from statement A by changing: $92.3 → $97.3. Only statement A needs checking.

**Why this label:** Synthetic: statement A with one number changed ($92.3 → $97.3), so they cannot both be true.

- [ ] checked

## c38 — gold label: genuine   (SYNTHETIC)

**Statement A**
> Operating income was $45.9 billion and increased 21%
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: consolidated
- Document: Microsoft press release, Q1 FY2027 results (filed 2026-10-28)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/789019/000119312526436122/msft-ex99_1.htm)  ·  Section: not recorded
- Search for: "Operating income was $45.9 billion and increased 21%"

**Statement B** — SYNTHETIC (not in any filing)
> Operating income was $41.9 billion and increased 21%
- Company: Microsoft (MSFT) · Period: Q1 FY2027 · Scope: consolidated
- Made from statement A by changing: $45.9 → $41.9. Only statement A needs checking.

**Why this label:** Synthetic: statement A with one number changed ($45.9 → $41.9), so they cannot both be true.

- [ ] checked

## c39 — gold label: genuine   (SYNTHETIC)

**Statement A**
> The Company posted quarterly revenue of $109.4 billion, up 16 percent year over year.
- Company: Apple (AAPL) · Period: Q3 FY2026 · Scope: consolidated
- Document: Apple press release, Q3 FY2026 results (filed 2026-07-30)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/320193/000032019326000018/a8-kex991q3202606272026.htm)  ·  Section: not recorded
- Search for: "quarterly revenue of $109.4 billion, up 16"

**Statement B** — SYNTHETIC (not in any filing)
> The Company posted quarterly revenue of $104.9 billion, up 16 percent year over year.
- Company: Apple (AAPL) · Period: Q3 FY2026 · Scope: consolidated
- Made from statement A by changing: $109.4 → $104.9. Only statement A needs checking.

**Why this label:** Synthetic: statement A with one number changed ($109.4 → $104.9), so they cannot both be true.

- [ ] checked

## c40 — gold label: genuine   (SYNTHETIC)

**Statement A**
> Revenue was $115.8 billion, up 103% from a year ago and up 20% sequentially.
- Company: NVIDIA (NVDA) · Period: Q3 FY2027 · Scope: consolidated
- Document: NVIDIA 10-Q for the quarter ended October 25, 2026 (filed 2026-12-09)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000101/nvda-20261025.htm)  ·  Section: Item 2. Management’s Discussion and Analysis of Financial Condition and Results of Operations
- Search for: "Revenue was $115.8 billion, up 103% from"

**Statement B** — SYNTHETIC (not in any filing)
> Revenue was $125.8 billion, up 103% from a year ago and up 20% sequentially.
- Company: NVIDIA (NVDA) · Period: Q3 FY2027 · Scope: consolidated
- Made from statement A by changing: $115.8 → $125.8. Only statement A needs checking.

**Why this label:** Synthetic: statement A with one number changed ($115.8 → $125.8), so they cannot both be true.

- [ ] checked

## c41 — gold label: genuine   (SYNTHETIC)

**Statement A**
> Fourth-quarter revenue was $13.7 billion, down 4% year-over-year (YoY).
- Company: Intel (INTC) · Period: Q4 FY2025 · Scope: consolidated
- Document: Intel press release, Q4 FY2025 results (filed 2026-01-22)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/50863/000005086326000009/q425earningsrelease.htm)  ·  Section: not recorded
- Search for: "Fourth-quarter revenue was $13.7 billion, down 4%"

**Statement B** — SYNTHETIC (not in any filing)
> Fourth-quarter revenue was $12.7 billion, down 4% year-over-year (YoY).
- Company: Intel (INTC) · Period: Q4 FY2025 · Scope: consolidated
- Made from statement A by changing: $13.7 → $12.7. Only statement A needs checking.

**Why this label:** Synthetic: statement A with one number changed ($13.7 → $12.7), so they cannot both be true.

- [ ] checked

## c42 — gold label: genuine   (SYNTHETIC)

**Statement A**
> For the full year 2025, AMD reported record revenue of $34.6 billion
- Company: AMD (AMD) · Period: FY2025 · Scope: consolidated
- Document: AMD press release, FY2025 results (filed 2026-02-03)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/2488/000000248826000014/q42025991.htm)  ·  Section: not recorded
- Search for: "For the full year 2025, AMD reported"

**Statement B** — SYNTHETIC (not in any filing)
> For the full year 2025, AMD reported record revenue of $36.4 billion
- Company: AMD (AMD) · Period: FY2025 · Scope: consolidated
- Made from statement A by changing: $34.6 → $36.4. Only statement A needs checking.

**Why this label:** Synthetic: statement A with one number changed ($34.6 → $36.4), so they cannot both be true.

- [ ] checked

## c43 — gold label: genuine   (SYNTHETIC)

**Statement A**
> Total net revenue | $34,639 | $25,785
- Company: AMD (AMD) · Period: FY2025 · Scope: consolidated
- Document: AMD 10-K for the fiscal year ended December 27, 2025 (filed 2026-02-04)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/2488/000000248826000018/amd-20251227.htm)  ·  Section: ITEM 7. MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS
- Search for: "Total net revenue 34,639"

**Statement B** — SYNTHETIC (not in any filing)
> Total net revenue | $38,639 | $25,785
- Company: AMD (AMD) · Period: FY2025 · Scope: consolidated
- Made from statement A by changing: $34,639 → $38,639. Only statement A needs checking.

**Why this label:** Synthetic: statement A with one number changed ($34,639 → $38,639), so they cannot both be true.

- [ ] checked

## c44 — gold label: genuine   (SYNTHETIC)

**Statement A**
> Data Center revenue was $51.2 billion, up 66% from a year ago and up 25% sequentially
- Company: NVIDIA (NVDA) · Period: Q3 FY2026 · Scope: Data Center
- Document: NVIDIA 10-Q for the quarter ended October 26, 2025 (filed 2025-11-19)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000230/nvda-20251026.htm)  ·  Section: Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations
- Search for: "Data Center revenue was $51.2 billion, up"

**Statement B** — SYNTHETIC (not in any filing)
> Data Center revenue was $51.2 billion, up 46% from a year ago and up 25% sequentially
- Company: NVIDIA (NVDA) · Period: Q3 FY2026 · Scope: Data Center
- Made from statement A by changing: 66% → 46%. Only statement A needs checking.

**Why this label:** Synthetic: statement A with one number changed (66% → 46%), so they cannot both be true.

- [ ] checked

## c35 — gold label: none   (real)

**Statement A**
> Total net sales | 109,417 | 94,036 | 364,357
- Company: Apple (AAPL) · Period: Q3 FY2026 · Scope: consolidated
- Document: Apple 10-Q for the quarter ended June 27, 2026 (filed 2026-07-31)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/320193/000032019326000020/aapl-20260627.htm)  ·  Section: Part II
- Search for: "Total net sales 109,417"

**Statement B**
> Total net sales | $109,417 | $94,036 | 16%
- Company: Apple (AAPL) · Period: Q3 FY2026 · Scope: consolidated
- Document: Apple 10-Q for the quarter ended June 27, 2026 (filed 2026-07-31)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/320193/000032019326000020/aapl-20260627.htm)  ·  Section: Item 2. Management’s Discussion and Analysis of Financial Condition and Results of Operations
- Search for: "Total net sales 109,417"

**Why this label:** Same figure in both documents: no conflict.

- [ ] checked

## c36 — gold label: none   (real)

**Statement A**
> Net income (loss) attributable to Intel | $3,320 | $4,063
- Company: Intel (INTC) · Period: Q3 FY2026 · Scope: consolidated
- Document: Intel press release, Q3 FY2026 results (filed 2026-10-29)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/50863/000005086326000188/q326earningsrelease.htm)  ·  Section: not recorded
- Search for: "Net income (loss) attributable to Intel 3,320"

**Statement B**
> Net income (loss) attributable to Intel | $3,320 | $4,063 | $( 11,441 ) | $324
- Company: Intel (INTC) · Period: Q3 FY2026 · Scope: consolidated
- Document: Intel 10-Q for the quarter ended September 26, 2026 (filed 2026-10-30)
- Link: [open filing](https://www.sec.gov/Archives/edgar/data/50863/000005086326000191/intc-20260926.htm)  ·  Section: not recorded
- Search for: "Net income (loss) attributable to Intel 3,320"

**Why this label:** Same figure in both documents: no conflict.

- [ ] checked
