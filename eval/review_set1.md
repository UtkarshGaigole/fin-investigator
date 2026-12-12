# Evaluation questions, set 1: review sheet

AI-drafted. For each question: open the link, find the quote (Ctrl+F a few words), check the answer.

## q01 (exact, INTC)

**Question:** What does Intel's 10-K say under 'Item 1C. Cybersecurity' about who leads its cybersecurity program and who that person reports to?

**Answer:** A CISO who reports to the CIO; CISO in role since 2015 (ex-McAfee CSO); reports regularly to the Audit & Finance Committee or the Board.

1. [0000050863-26-000011](https://www.sec.gov/Archives/edgar/data/50863/000005086326000011/intc-20251227.htm), Cybersecurity (Item 1C): "CISO, who reports to our CIO"

- [x] checked

## q02 (exact, NVDA)

**Question:** According to NVIDIA's fiscal 2026 10-K 'Human Capital Management' section, how many employees did NVIDIA have and in how many countries?

**Answer:** About 42,000 employees in 38 countries (31,000 in R&D; 11,000 in sales, marketing, operations and admin).

1. [0001045810-26-000021](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm), Item 1 Business - Human Capital Management: "approximately 42,000 employees in 38 countries"

- [x] checked

## q03 (exact, AAPL)

**Question:** What percentage of Apple's 2026 total net sales came through 'indirect distribution channels'?

**Answer:** About 60% of total net sales.

1. [0000320193-26-000026](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm), Item 1 Business - Markets and Distribution: "indirect distribution channels accounted for approximately 60% of total net sales"

- [x] checked

## q04 (exact, MSFT)

**Question:** In Microsoft's 10-Q for the quarter ended September 30, 2026, Note 16, what does the 'Agents and Infra' segment bring together?

**Answer:** Applications and agents, the multi-model system, and Azure infrastructure (Azure, Microsoft 365 cloud, productivity/server licensing, industry solutions).

1. [0001193125-26-436133](https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm), Note 16 - Segment Information and Geographic Data: "brings together our applications and agents, our multi-model system, and Azure infrastructure"

- [x] checked

## q05 (semantic, AMD)

**Question:** How does AMD describe its dependence on outside chip manufacturers?

**Answer:** All wafers are made by third-party foundries: TSMC for all CPU/GPU wafers at 7 nm or smaller, GF mostly for larger nodes; TSMC/UMC/Samsung for programmable logic. If TSMC can't supply enough, it could materially hurt AMD.

1. [0000002488-26-000018](https://www.sec.gov/Archives/edgar/data/2488/000000248826000018/amd-20251227.htm), Item 1A Risk Factors: "We utilize third-party wafer foundries to fabricate the silicon wafers for all of our products"

- [x] checked

## q06 (semantic, AAPL)

**Question:** Does Apple rely on just one or a handful of vendors for some of its parts, and why does that matter?

**Answer:** Yes: certain components come from single or limited sources, exposing Apple to significant supply and pricing risks.

1. [0000320193-26-000026](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm), Item 1A Risk Factors: "obtains certain components from single or limited sources"

Alternatives in pooled_judgments.csv: 3 chunks (0000320193-25-000079, 0000320193-26-000026)

- [x] checked

## q07 (semantic, NVDA)

**Question:** What does NVIDIA say about U.S. government limits on where it is allowed to sell its AI chips?

**Answer:** Over the past three years it has faced shifting and expanding export control restrictions; China rules depend on chip processing performance, performance density, interconnect and memory bandwidth; the USG has also imposed worldwide controls.

1. [0001045810-26-000021](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm), Item 1 Business - government regulation: "shifting and expanding export control restrictions"

Alternatives in pooled_judgments.csv: 8 chunks (0001045810-25-000230, 0001045810-26-000021, 0001045810-26-000075, NVDA_FY2026_annual_report.pdf)

- [x] checked

## q08 (semantic, INTC)

**Question:** Did Intel sell off part of its programmable-chip business in 2025?

**Answer:** Yes: on September 12, 2025 Intel completed the divestiture of 51% of Altera; Altera was deconsolidated and the retained stake is an equity-method investment.

1. [0000050863-26-000011](https://www.sec.gov/Archives/edgar/data/50863/000005086326000011/intc-20251227.htm), Segment overview / Altera: "completed the divestiture of 51% of Altera"

Alternatives in pooled_judgments.csv: 1 chunks (0000050863-26-000011)

- [x] checked

## q09 (temporal, NVDA)

**Question:** What was NVIDIA's revenue in its most recent quarter?

**Answer:** $115,844 million for Q3 FY2027 (ended Oct 25, 2026), vs $57,006 million a year earlier.

1. [0001045810-26-000101](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000101/nvda-20261025.htm), Condensed Consolidated Statements of Income: "Revenue $ 115,844"

- [x] checked

## q10 (temporal, MSFT)

**Question:** What was Microsoft's total revenue in its most recent quarter, and how did it compare with the same quarter a year earlier?

**Answer:** $92,279 million for the quarter ended Sep 30, 2026, vs $77,673 million (about +19%).

1. [0001193125-26-436133](https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm), Income Statements: "Total revenue 92,279 77,673"

- [x] checked

## q11 (temporal, AAPL)

**Question:** How much did Apple's total net sales grow in fiscal 2026 compared with fiscal 2025?

**Answer:** $478,834 million in 2026 vs $416,161 million in 2025, up 15%.

1. [0000320193-26-000026](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm), Item 7 MD&A - Segment Operating Performance: "Total net sales $ 478,834 15 % $ 416,161"

- [x] checked

## q12 (temporal, INTC)

**Question:** What was Intel's GAAP gross margin in Q3 2026 versus Q3 2025?

**Answer:** 43.0% in Q3 2026 vs 38.2% in Q3 2025 (up 4.8 points).

1. [0000050863-26-000188](https://www.sec.gov/Archives/edgar/data/50863/000005086326000188/q326earningsrelease.htm), Q3 2026 earnings release (8-K Ex. 99.1) - GAAP table: "Gross margin 43.0% 38.2% up 4.8 ppts"

- [x] checked

## q13 (relational, AAPL;AMD;INTC;MSFT;NVDA)

**Question:** Which of the five companies name TSMC as a supplier or manufacturing partner?

**Answer:** AMD, NVIDIA and Intel. Intel uses TSMC for some tiles/products and also calls it its main foundry competitor. Apple and Microsoft do not mention TSMC in their latest 10-K.

1. [0000002488-26-000018](https://www.sec.gov/Archives/edgar/data/2488/000000248826000018/amd-20251227.htm), Item 1A: "We rely on Taiwan Semiconductor Manufacturing Company Limited (TSMC)"
2. [0001045810-26-000021](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm), Item 1 Business: "We utilize foundries, such as Taiwan Semiconductor Manufacturing Company Limited, or TSMC"
3. [0000050863-26-000011](https://www.sec.gov/Archives/edgar/data/50863/000005086326000011/intc-20251227.htm), Manufacturing: "utilized third-party foundry manufacturing capacity, including at one of our key foundry competitors, TSMC"

Alternatives in pooled_judgments.csv: 10 chunks (0000002488-25-000012, 0000002488-26-000076, 0000002488-26-000123, 0000050863-25-000009, 0000050863-26-000011, 0001045810-25-000023, 0001045810-26-000021, INTC_FY2025_annual_report.pdf)

- [x] checked

## q14 (relational, AAPL;AMD;INTC;MSFT;NVDA)

**Question:** Which of the five companies disclose a deal or partnership with OpenAI in their latest 10-K, and what kind?

**Answer:** AMD: product purchase agreement (Oct 2025) to deploy 6 GW of AMD GPUs. Microsoft: long-term strategic partnership since 2019, extended Oct 2025 and Apr 2026. NVIDIA: finalizing an investment and partnership agreement (not completed). Apple and Intel: none.

1. [0000002488-26-000018](https://www.sec.gov/Archives/edgar/data/2488/000000248826000018/amd-20251227.htm), Item 1 Business: "product purchase agreement with OpenAI OpCo, LLC"
2. [0001193125-26-323660](https://www.sec.gov/Archives/edgar/data/789019/000119312526323660/msft-20260630.htm), Item 7 MD&A: "long-term strategic partnership with OpenAI"
3. [0001045810-26-000021](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm), Item 1A: "finalizing an investment and partnership agreement with OpenAI"

Alternatives in pooled_judgments.csv: 9 chunks (0000002488-26-000018, 0001045810-26-000021, 0001193125-26-129106, 0001193125-26-323660, 0001193125-26-427876, 0001193125-26-436149, NVDA_FY2026_annual_report.pdf)

- [x] checked

## q15 (relational, AMD;INTC;NVDA)

**Question:** Which companies say they use Samsung to manufacture their chips?

**Answer:** AMD (programmable logic ICs) and NVIDIA (foundry). Intel mentions Samsung only as a foundry its competitors use, not as its own supplier.

1. [0000002488-26-000018](https://www.sec.gov/Archives/edgar/data/2488/000000248826000018/amd-20251227.htm), Item 1A: "we also utilize TSMC, United Microelectronics Corporation (UMC) and Samsung"
2. [0001045810-26-000021](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm), Item 1 Business: "We utilize foundries, such as Taiwan Semiconductor Manufacturing Company Limited, or TSMC, and Samsung"

Alternatives in pooled_judgments.csv: 4 chunks (0001045810-25-000023, 0001045810-26-000021, NVDA_FY2026_annual_report.pdf)

- [x] checked

## q16 (relational, AMD;NVDA)

**Question:** Compare NVIDIA's and AMD's revenue in their most recent quarters.

**Answer:** NVIDIA: $115,844M (quarter ended Oct 25, 2026). AMD: $13,377M (quarter ended Sep 26, 2026, vs $9,246M a year earlier). NVIDIA's is roughly 8.7x AMD's.

1. [0001045810-26-000101](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000101/nvda-20261025.htm), Income Statement: "Revenue $ 115,844"
2. [0000002488-26-000191](https://www.sec.gov/Archives/edgar/data/2488/000000248826000191/amd-20260926.htm), Income Statement: "Net revenue $ 13,377 $ 9,246"

Alternatives in pooled_judgments.csv: 3 chunks (0000002488-26-000188, 0001045810-26-000088)

- [x] checked

## mq01 (multi_hop, MSFT)

**Question:** Was Microsoft's revenue growth in Q1 FY2027 faster or slower than its growth for full-year FY2026?

**Answer:** Faster: Q1 FY2027 revenue grew 18.8% ($92,279M vs $77,673M; release rounds to 19%); FY2026 revenue grew 17.8% ($331,839M vs $281,724M).

1. [0001193125-26-323660](https://www.sec.gov/Archives/edgar/data/789019/000119312526323660/msft-20260630.htm), Income Statements: "Total revenue 331,839 281,724"
2. [0001193125-26-436122](https://www.sec.gov/Archives/edgar/data/789019/000119312526436122/msft-ex99_1.htm), Earnings release: "Revenue was $92.3 billion and increased 19%"

- [x] checked

## mq02 (multi_hop, MSFT)

**Question:** In which segment did Microsoft report LinkedIn in FY2026, and where is LinkedIn revenue reported now?

**Answer:** FY2026: Productivity and Business Processes. Now split: Talent and Sales Solutions in Agents and Infra; Marketing Solutions and Premium Subscriptions in Devices and Consumer.

1. [0001193125-26-323660](https://www.sec.gov/Archives/edgar/data/789019/000119312526323660/msft-20260630.htm), Note 18 - Productivity and Business Processes: "LinkedIn, including Talent Solutions, Marketing Solutions, Premium Subscriptions, and Sales Solutions"
2. [0001193125-26-436133](https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm), Note 16 - Agents and Infra: "comprising LinkedIn Talent Solutions and Sales Solutions"
3. [0001193125-26-436133](https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm), Note 16 - Devices and Consumer: "LinkedIn Marketing Solutions and Premium Subscriptions"

- [x] checked

## mq03 (multi_hop, MSFT)

**Question:** Did Microsoft's commercial remaining performance obligation rise or fall between June 30 and September 30, 2026?

**Answer:** Fell slightly: $678 billion (June 30) to $677 billion (Sep 30). Both figures are rounded to whole billions, so the exact change is unknown. The growth rates (84% and 73%) are year-on-year, so they do not conflict.

1. [0001193125-26-323660](https://www.sec.gov/Archives/edgar/data/789019/000119312526323660/msft-20260630.htm), Item 7 MD&A highlights: "commercial remaining performance obligation increased 84% to $678 billion"
2. [0001193125-26-436122](https://www.sec.gov/Archives/edgar/data/789019/000119312526436122/msft-ex99_1.htm), Earnings release: "commercial remaining performance obligation increased 73% to $677 billion"

- [x] checked

## mq04 (multi_hop, AAPL)

**Question:** Did Greater China's share of Apple's net sales rise from fiscal 2025 to the first nine months of fiscal 2026?

**Answer:** Yes: about 15.5% ($64,377M of $416,161M) in FY2025 vs about 17.8% ($64,839M of $364,357M) in the first nine months of FY2026. Caveat: 12 months vs 9 months, so not fully comparable.

1. [0000320193-25-000079](https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/aapl-20250927.htm), Note 13 Segment Information: "Greater China 64,377"
2. [0000320193-25-000079](https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/aapl-20250927.htm), Statements of Operations: "Total net sales 416,161"
3. [0000320193-26-000020](https://www.sec.gov/Archives/edgar/data/320193/000032019326000020/aapl-20260627.htm), Note 10 Segment Information (nine months): "$ 64,839 $ 24,368 $ 30,151"
4. [0000320193-26-000020](https://www.sec.gov/Archives/edgar/data/320193/000032019326000020/aapl-20260627.htm), Statements of Operations: "Total net sales 109,417 94,036 364,357"

- [x] checked

## q21 (contradiction, AAPL)

**Question:** Is Apple's 'Other non-current assets' for September 27, 2025 the same in the FY2025 10-K and the June 2026 10-Q?

**Answer:** No. The FY2025 10-K shows $83,727M; the June 2026 10-Q (and the FY2026 10-K) show $72,634M for the same date. Both later filings say prior-period amounts were reclassified.

1. [0000320193-25-000079](https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/aapl-20250927.htm), Balance Sheet: "Other non-current assets 83,727"
2. [0000320193-26-000020](https://www.sec.gov/Archives/edgar/data/320193/000032019326000020/aapl-20260627.htm), Condensed Balance Sheet: "Other non-current assets 77,557 72,634"
3. [0000320193-26-000020](https://www.sec.gov/Archives/edgar/data/320193/000032019326000020/aapl-20260627.htm), Note 1: "Certain prior period amounts in the condensed consolidated financial statements and accompanying notes have been reclassified"

- [x] checked

## q22 (contradiction, NVDA)

**Question:** Does NVIDIA's Q3 FY2027 press release revenue agree with the 10-Q for the same quarter?

**Answer:** Yes. The press release says $115.8 billion; the 10-Q shows $115,844 million.

1. [0001045810-26-000088](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000088/q3fy27pr.htm), Press release (8-K Ex. 99.1): "revenue for the third quarter ended October 25, 2026, of $115.8 billion"
2. [0001045810-26-000101](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000101/nvda-20261025.htm), Income Statement: "Revenue $ 115,844"

- [x] checked

## q23 (contradiction, MSFT)

**Question:** Microsoft's earnings release says Agents and Infra revenue grew 25%. Does the 10-Q segment note support that?

**Answer:** Yes, after rounding: Note 16 shows $76,795M vs $61,672M, about +24.5%, which rounds to 25%; the release says $76.8 billion.

1. [0001193125-26-436122](https://www.sec.gov/Archives/edgar/data/789019/000119312526436122/msft-ex99_1.htm), Earnings release (8-K Ex. 99.1): "Revenue in Agents and Infra was $76.8 billion and increased 25%"
2. [0001193125-26-436133](https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm), Note 16: "Agents and Infra Revenue $ 76,795 $ 61,672"

- [x] checked

## q24 (unanswerable, AAPL)

**Question:** What was Apple's revenue in fiscal 2030?

**Answer:** Not available: the latest filing covers fiscal 2026. The system should refuse instead of guessing.

_No evidence (unanswerable)._

- [x] checked

## q25 (unanswerable, MSFT)

**Question:** What revenue did Microsoft's Intelligent Cloud segment report for the quarter ended September 30, 2026?

**Answer:** Not available: from FY2027 Microsoft reports only two segments, Agents and Infra and Devices and Consumer. 'Intelligent Cloud' does not appear in that 10-Q. False-premise question.

1. [0001193125-26-436133](https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm), Note 16: "two segments: Agents and Infra, and Devices and Consumer"

- [x] checked
