# Evidence-dependency test (requirement D)

Requirement D: the final answer depends on combined evidence, not on a single passage. Test: leave-one-source-out
ablation on the saved evidence of the official run (`eval/answers/qwen3_4b_seed42_run1/`).
Script: `scripts/eval_dependency.py`; raw runs: `eval/dependency/<qid>.json`; Ollama 0.40.22, qwen3:4b, official
config, generator / verifier / retrieval unchanged.

## Method

1. **Selection.** The run1 questions whose supported claims (facts + inferences) cite evidence from at least 2
   different documents. A document is an evidence item's `source`: the accession number, or the file name for a
   PDF without one. Result: 18 of 50 questions (q04, q05, q06, q10, q13, q14, q15, q16, q21, q22, q23, q27, q29,
   q31, q33, q40, q43, q45). Their documents are listed above each table below.
2. **Runs, on the saved evidence list (no new retrieval).**
   - *Control:* generate + verify again with the full evidence. Ollama 0.40.22 is not fully deterministic at
     seed 42, so each ablation is compared with this control, not with run1.
   - *One document removed:* generate + verify with every evidence item of that document removed. The remaining
     items are renumbered E1..En in their original order, so the model sees an ordinary prompt. Citations are
     mapped back to the original E-ids, which the tables use, and the mapping is stored in the JSON.
   - Verification uses `retry_allowed=False`, because a retry would retrieve new evidence. For q22 and q33, which
     were retried in run1, the saved evidence already includes the retry items, and run1's final step was exactly
     this one.
   - 18 controls + 50 removals = **68 generate+verify runs, 7.4 min** (warm model; median 7.3 s per control,
     5.9 s per removal run; generation is 98 % of the time).
3. **Automatic criterion (as specified).** A removal run *loses* something when, compared with the control, it
   abstains, has fewer supported claims, loses the control's supported inference, or gets a coverage gap the
   control did not have. A question **depends on the combination** when the control has a supported answer and
   *every* removal loses something.
4. **Content reading (by hand, from the claims in the JSON files).** The automatic criterion counts claims.
   It can be wrong in both directions:
   - Text that appears twice gives two claims, and removing one copy "loses" a claim (q27).
   - A removal can keep the claim count while the answer becomes wrong (q22) or no longer answers half of the
     question (q45).

   So each question also gets a judgement of whether a correct answer needs more than one document.

## Totals

| | automatic criterion | content reading |
|---|---|---|
| depends on the combination | **5**: q06, q14, q16, q27, q40 | **6**: q14, q16, q22, q40, q43, q45 |
| one document suffices (same text or number in another document) | 13 | 11: q04, q05, q06, q10, q13, q15, q23, q27, q29, q31, q33 |
| not demonstrable (control noise) | 0 | 1: q21 |
| control differs from run1 (noise) | 4: q04, q16, q21, q33 | |

### Why a source can be removed without loss (13 automatic "survives")

- **The same passage is in another document of the same company (8 questions).** This is the most common reason.
  - Repeated text: q04 (Note 16 text in the 10-Q and the annual-report PDF), q05 (the same supplier sentence in
    two 8-Ks), q13 and q15 (TSMC / Samsung sentences in the FY2025 and FY2026 10-Ks and the PDF), q29 (the App
    Store risk factor in four filings), q31 (climate boilerplate in 8 AMD filings).
  - A copy of the same filing: q33 (the FY2026 annual-report PDF is a copy of the FY2026 10-K).
  - In q23 the 8-K adds nothing: the 25 % to be checked is already in the question, and the 10-Q segment note
    supports it alone.
- **The same numbers are in the other document.** q10: the 10-Q holds both the current and the year-earlier
  quarter, so the 8-K press release is redundant.
- **The same number under a different label.** q43: without the FY2025 10-K, the model takes "$2.2 billion" from
  the Q3-2025 10-Q, where it is *year-to-date* 2025, and calls it whole-year. The verifier accepts it, because the
  number matches and it does not check "whole-year" against a nine-month period. The conclusion is still right
  ($3,969M > $2.2bn), but a document with a 2025 figure is still needed, so by content q43 depends on two
  documents.
- **The answer changes and the count does not notice.**
  - q22: without the Q3 FY2027 10-Q, the model compares the press release ($115.8bn) with the *Q2* 10-Q
    ($96,221M) and concludes "does not match". The verifier supports it (both numbers are in the cited text, and
    the claim names the July quarter correctly). The answer is wrong.
  - q45: without the original 10-K, only the 10-K/A version is left (and the reverse), so "do they disagree"
    cannot be answered.

  Both questions depend on the combination by content.

### Automatic "depends" that is only duplication

- **q27:** both 10-Ks contain the same Item 1B sentence. Removing the FY2025 10-K gives *accept* with one claim
  instead of two, and removing the FY2026 10-K makes the model abstain, although the FY2025 sentence is still
  there. One document suffices; what this run shows is model behaviour, not dependence.
- **q06:** the June 2026 10-Q answers alone; the December 10-Q only adds the September 2025 percentages. Without
  the June 10-Q the model abstains, although the December 10-Q states the same kind of concentration.

### Noise (control vs run1)

- **q16:** run1 accepted with a supported comparison. This control stated both revenues but no comparison
  (*partial*, gap "no supported comparison"). A one-question smoke run of the same script just before the full
  run gave *accept*, 3 claims including the inference. So two controls on identical prompts differed.
- **q21:** run1 had a supported "not the same" inference; the control kept only the 10-K fact (one document), so
  the combination cannot be shown from this control.
- **q04, q33:** same decision as run1, but the control cites one document fewer (the duplicate copy).

These differences fit the 0.40.22 noise band in `eval/experiments_g.md`. Because of it, a single removal run that
loses one claim (e.g. q31) is weak evidence on its own. The strong cases are the ones where removal makes the
model abstain or drops a whole company or side (q16, q40, q43, q14, q22).

## Worked examples

**1. q16, "Compare NVIDIA's and AMD's revenue in their most recent quarters."**
The evidence comes from two filings: NVIDIA's 10-Q for the quarter ended 25 Oct 2026 (E1, E3, E5, E9) and AMD's
10-Q for the quarter ended 26 Sep 2026 (E7, E10).

- With both, the system states NVIDIA $115,844M and AMD $13,377M, each verified against its own 10-Q (in run1 and
  the smoke run, also the inference "NVIDIA's revenue ($115,844 million) is significantly higher than AMD's
  ($13,377 million)", about 8.7 times).
- Remove the NVIDIA 10-Q: only AMD's revenue is left. The verifier reports "no supported claim for NVDA" and "no
  supported comparison".
- Remove the AMD 10-Q: the model abstains ("AMD's most recent quarter revenue" missing).

Neither filing alone can answer the question; only the pair can. That is what the coverage check in the verifier
enforces.

**2. q40, "Did Microsoft spend less on buybacks in the September 2026 quarter than in an average quarter of
fiscal 2026?"**
The answer combines two XBRL facts from two filings: Q1 FY2027 buybacks $4,379M (10-Q, E9) and FY2026 buybacks
$22,271M (10-K, E10).

- With both, the system accepts: three supported claims, including the inference "less".
- Remove the 10-Q: only the fiscal-2026 side remains, and no comparison can be supported.
- Remove the 10-K: only the September-quarter figure remains. Again "no supported comparison", decision partial.

The yes/no answer exists only when both filings are present.

Caveat: the control's wording is wrong in one place. It calls $22,271M the "average quarter", but that is the
full fiscal year; the average quarter is about $5,568M. The conclusion "less" still holds ($4,379M <
$5,568M), but the verifier passed the label because the number matched. This is the same weakness as in q43 and
q22: the verifier checks that numbers and periods appear in the evidence, not what they are called.

## What this shows for requirement D

- For questions that need two companies, two periods or two filings (q14, q16, q22, q40, q43, q45), removing one
  source makes the system abstain, drop a side, or lose the comparison. In q22 and q43 the model uses a weaker
  substitute instead, and the verifier does not always catch it.
- The answer is built from several documents and checked per claim against the cited ones.
- For single-fact questions, a "multi-document" citation usually means the same text or number is filed more than
  once (a 10-K and its PDF, repeated risk factors, a 10-Q and its press release). Removing a copy then costs
  nothing, which is the correct behaviour.

## Per-question tables

Columns: decision; supported claims (of which inferences); coverage gaps; documents cited by supported claims;
what was lost compared with the control; latency (generation + verification) in seconds. "− X" = all evidence
items of document X removed. The claims of each run are listed under each table.

### q04: In Microsoft's 10-Q for the quarter ended September 30, 2026, Note 16, what does the 'Agents and Infra' segment bring together?

Documents cited in run1: MSFT annual report PDF 2026-06-30 (`0001193125-26-436149`) E1,E4,E5,E7; MSFT 10-Q 2026-09-30 (`0001193125-26-436133`) E2,E3,E8; MSFT 8-K 2026-10-28 (`0001193125-26-436122`) E6

| run | decision | supported (inferences) | gaps | documents cited | lost vs control | latency s |
|---|---|---|---|---|---|---|
| control | accept | 1 (0) | – | MSFT annual report PDF 2026-06-30, MSFT 10-Q 2026-09-30 | – | 5.21 |
| − MSFT annual report PDF 2026-06-30 (`0001193125-26-436149`) (4 items) | partial | 1 (0) | – | MSFT 10-Q 2026-09-30 | **nothing** | 5.1 |
| − MSFT 10-Q 2026-09-30 (`0001193125-26-436133`) (3 items) | accept | 1 (0) | – | MSFT annual report PDF 2026-06-30 | **nothing** | 4.12 |
| − MSFT 8-K 2026-10-28 (`0001193125-26-436122`) (1 items) | accept | 1 (0) | – | MSFT annual report PDF 2026-06-30, MSFT 10-Q 2026-09-30 | **nothing** | 4.31 |

**Verdict:** survives removal of MSFT annual report PDF 2026-06-30 (`0001193125-26-436149`), MSFT 10-Q 2026-09-30 (`0001193125-26-436133`), MSFT 8-K 2026-10-28 (`0001193125-26-436122`) — control differs from run1: documents cited: run1 3 vs control 2

<details><summary>control: supported claims</summary>

- (fact) The 'Agents and Infra' segment brings together our applications and agents, our multi-model system, and Azure infrastructure. — E1, E2, E3, E4, E5, E7, E8 [0001193125-26-436149, 0001193125-26-436133]

</details>

<details><summary>− 0001193125-26-436149: supported claims</summary>

- (fact) The 'Agents and Infra' segment brings together our applications and agents, our multi-model system, and Azure infrastructure. — E2, E8 [0001193125-26-436133]

</details>

<details><summary>− 0001193125-26-436133: supported claims</summary>

- (fact) The 'Agents and Infra' segment brings together our applications and agents, our multi-model system, and Azure infrastructure. — E1, E4 [0001193125-26-436149]

</details>

<details><summary>− 0001193125-26-436122: supported claims</summary>

- (fact) The 'Agents and Infra' segment brings together our applications and agents, our multi-model system, and Azure infrastructure. — E1, E2, E3, E4, E5, E8 [0001193125-26-436149, 0001193125-26-436133]

</details>

### q05: How does AMD describe its dependence on outside chip manufacturers?

Documents cited in run1: AMD 8-K 2026-08-04 (`0000002488-26-000121`) E1; AMD 8-K 2026-02-03 (`0000002488-26-000014`) E3

| run | decision | supported (inferences) | gaps | documents cited | lost vs control | latency s |
|---|---|---|---|---|---|---|
| control | accept | 1 (0) | – | AMD 8-K 2026-08-04, AMD 8-K 2026-02-03 | – | 5.39 |
| − AMD 8-K 2026-08-04 (`0000002488-26-000121`) (1 items) | accept | 1 (1) | – | AMD 8-K 2026-02-03, 0000002488-26-000188 | **nothing** | 5.08 |
| − AMD 8-K 2026-02-03 (`0000002488-26-000014`) (1 items) | accept | 1 (0) | – | AMD 8-K 2026-08-04 | **nothing** | 4.97 |

**Verdict:** survives removal of AMD 8-K 2026-08-04 (`0000002488-26-000121`), AMD 8-K 2026-02-03 (`0000002488-26-000014`)

<details><summary>control: supported claims</summary>

- (fact) AMD describes its dependence on outside chip manufacturers by stating that it relies on third-party companies for design, manufacture and supply of motherboards, software, memory and other computer platform components — E1, E3 [0000002488-26-000121, 0000002488-26-000014]

</details>

<details><summary>− 0000002488-26-000121: supported claims</summary>

- (inference) AMD describes its dependence on outside chip manufacturers as a risk factor that is difficult to predict and generally beyond AMD's control — E3, E8 [0000002488-26-000014, 0000002488-26-000188]

</details>

<details><summary>− 0000002488-26-000014: supported claims</summary>

- (fact) AMD describes its dependence on outside chip manufacturers by stating that it relies on third-party companies for design, manufacture and supply of motherboards, software, memory and other computer platform components — E1 [0000002488-26-000121]

</details>

### q06: Does Apple rely on just one or a handful of vendors for some of its parts, and why does that matter?

Documents cited in run1: AAPL 10-Q 2026-06-27 (`0000320193-26-000020`) E1; AAPL 10-Q 2025-12-27 (`0000320193-26-000006`) E2

| run | decision | supported (inferences) | gaps | documents cited | lost vs control | latency s |
|---|---|---|---|---|---|---|
| control | partial | 5 (0) | – | AAPL 10-Q 2026-06-27, AAPL 10-Q 2025-12-27 | – | 9.58 |
| − AAPL 10-Q 2026-06-27 (`0000320193-26-000020`) (1 items) | abstain | 0 (0) | no supported claim for AAPL | – | abstain; supported claims 5->0; new gap: no supported claim for AAPL | 6.41 |
| − AAPL 10-Q 2025-12-27 (`0000320193-26-000006`) (1 items) | partial | 1 (0) | – | AAPL 10-Q 2026-06-27 | supported claims 5->1 | 7.8 |

**Verdict:** depends on the combination

<details><summary>control: supported claims</summary>

- (fact) Apple relies on two vendors that individually represent 10% or more of total vendor non-trade receivables — E1, E2 [0000320193-26-000020, 0000320193-26-000006]
- (fact) The largest vendor accounted for 47% of total vendor non-trade receivables as of June 27, 2026 — E1 [0000320193-26-000020]
- (fact) The second largest vendor accounted for 22% of total vendor non-trade receivables as of June 27, 2026 — E1 [0000320193-26-000020]
- (fact) The largest vendor accounted for 46% of total vendor non-trade receivables as of September 27, 2025 — E2 [0000320193-26-000006]
- (fact) The second largest vendor accounted for 23% of total vendor non-trade receivables as of September 27, 2025 — E2 [0000320193-26-000006]

</details>

<details><summary>− 0000320193-26-000020: supported claims</summary>


</details>

<details><summary>− 0000320193-26-000006: supported claims</summary>

- (fact) Apple relies on two vendors that individually represented 10% or more of total vendor non-trade receivables as of June 27, 2026 (47% and 22%) — E1 [0000320193-26-000020]

</details>

### q10: What was Microsoft's total revenue in its most recent quarter, and how did it compare with the same quarter a year earlier?

Documents cited in run1: MSFT 10-Q 2026-09-30 (`0001193125-26-436133`) E1,E2,E3,E4,E5,E6,E7,E9; MSFT 8-K 2026-10-28 (`0001193125-26-436122`) E8

| run | decision | supported (inferences) | gaps | documents cited | lost vs control | latency s |
|---|---|---|---|---|---|---|
| control | accept | 2 (1) | – | MSFT 10-Q 2026-09-30, MSFT 8-K 2026-10-28 | – | 7.21 |
| − MSFT 10-Q 2026-09-30 (`0001193125-26-436133`) (8 items) | partial | 1 (1) | – | MSFT 8-K 2026-10-28 | supported claims 2->1 | 4.37 |
| − MSFT 8-K 2026-10-28 (`0001193125-26-436122`) (1 items) | accept | 3 (1) | – | MSFT 10-Q 2026-09-30 | **nothing** | 6.55 |

**Verdict:** survives removal of MSFT 8-K 2026-10-28 (`0001193125-26-436122`)

<details><summary>control: supported claims</summary>

- (fact) Microsoft's total revenue for the most recent quarter (ended September 30, 2026) was $92,279 million. — E1, E2, E3, E4, E5, E6, E7, E8, E9 [0001193125-26-436133, 0001193125-26-436122]
- (inference) This represents a 19% increase compared to the same quarter a year earlier (ended September 30, 2025), which had revenue of $77,673 million. — E1, E2, E3, E4, E5, E6, E7, E8, E9 [0001193125-26-436133, 0001193125-26-436122]

</details>

<details><summary>− 0001193125-26-436133: supported claims</summary>

- (inference) Microsoft's total revenue increased 25% compared to the same quarter a year earlier — E8 [0001193125-26-436122]

</details>

<details><summary>− 0001193125-26-436122: supported claims</summary>

- (fact) Microsoft's total revenue for the quarter ended September 30, 2026 was $92,279 million — E1, E2, E3, E4, E5, E6, E7, E9 [0001193125-26-436133]
- (fact) Microsoft's total revenue for the quarter ended September 30, 2025 was $77,673 million — E1, E2, E3, E4, E5, E6, E7, E9 [0001193125-26-436133]
- (inference) Microsoft's total revenue increased by 19% compared to the same quarter in 2025 — E1, E2, E3, E4, E5, E6, E7, E9 [0001193125-26-436133]

</details>

### q13: Which of the five companies name TSMC as a supplier or manufacturing partner?

Documents cited in run1: NVDA 10-K 2026-01-25 (`0001045810-26-000021`) E2; NVDA 10-K 2025-01-26 (`0001045810-25-000023`) E3; NVDA annual report PDF 2026-01-25 (`NVDA_FY2026_annual_report.pdf`) E8

| run | decision | supported (inferences) | gaps | documents cited | lost vs control | latency s |
|---|---|---|---|---|---|---|
| control | partial | 1 (0) | – | NVDA 10-K 2026-01-25, NVDA 10-K 2025-01-26, NVDA annual report PDF 2026-01-25 | – | 7.44 |
| − NVDA 10-K 2026-01-25 (`0001045810-26-000021`) (1 items) | partial | 1 (0) | – | NVDA 10-K 2025-01-26, NVDA annual report PDF 2026-01-25 | **nothing** | 5.35 |
| − NVDA 10-K 2025-01-26 (`0001045810-25-000023`) (1 items) | partial | 1 (0) | – | NVDA 10-K 2026-01-25, NVDA annual report PDF 2026-01-25 | **nothing** | 7.06 |
| − NVDA annual report PDF 2026-01-25 (`NVDA_FY2026_annual_report.pdf`) (1 items) | partial | 1 (0) | – | NVDA 10-K 2026-01-25, NVDA 10-K 2025-01-26 | **nothing** | 7.18 |

**Verdict:** survives removal of NVDA 10-K 2026-01-25 (`0001045810-26-000021`), NVDA 10-K 2025-01-26 (`0001045810-25-000023`), NVDA annual report PDF 2026-01-25 (`NVDA_FY2026_annual_report.pdf`)

<details><summary>control: supported claims</summary>

- (fact) NVDA names TSMC as a foundry for producing semiconductor wafers — E2, E3, E8 [0001045810-26-000021, 0001045810-25-000023, NVDA_FY2026_annual_report.pdf]

</details>

<details><summary>− 0001045810-26-000021: supported claims</summary>

- (fact) NVDA utilizes TSMC to produce semiconductor wafers — E3, E8 [0001045810-25-000023, NVDA_FY2026_annual_report.pdf]

</details>

<details><summary>− 0001045810-25-000023: supported claims</summary>

- (fact) NVDA names TSMC as a supplier or manufacturing partner for semiconductor wafers — E2, E8 [0001045810-26-000021, NVDA_FY2026_annual_report.pdf]

</details>

<details><summary>− NVDA_FY2026_annual_report.pdf: supported claims</summary>

- (fact) NVDA names TSMC as a supplier or manufacturing partner for semiconductor wafers — E2, E3 [0001045810-26-000021, 0001045810-25-000023]

</details>

### q14: Which of the five companies disclose a deal or partnership with OpenAI in their latest 10-K, and what kind?

Documents cited in run1: MSFT annual report PDF 2026-06-30 (`0001193125-26-436149`) E1,E7; MSFT 10-K 2026-06-30 (`0001193125-26-323660`) E5; MSFT annual report PDF 2026-06-30 (`0001193125-26-427876`) E6; AMD annual report PDF 2025-12-27 (`0001193125-26-129106`) E3; AMD 10-K 2025-12-27 (`0000002488-26-000018`) E8

| run | decision | supported (inferences) | gaps | documents cited | lost vs control | latency s |
|---|---|---|---|---|---|---|
| control | partial | 2 (2) | – | MSFT annual report PDF 2026-06-30, MSFT 10-K 2026-06-30, MSFT annual report PDF 2026-06-30, AMD annual report PDF 2025-12-27, AMD 10-K 2025-12-27 | – | 8.85 |
| − MSFT annual report PDF 2026-06-30 (`0001193125-26-436149`) (2 items) | partial | 2 (0) | – | AMD annual report PDF 2025-12-27, AMD 10-K 2025-12-27, MSFT annual report PDF 2026-06-30, MSFT 10-K 2026-06-30 | inference lost | 7.9 |
| − MSFT 10-K 2026-06-30 (`0001193125-26-323660`) (1 items) | partial | 1 (0) | – | AMD annual report PDF 2025-12-27, AMD 10-K 2025-12-27 | supported claims 2->1; inference lost | 7.23 |
| − MSFT annual report PDF 2026-06-30 (`0001193125-26-427876`) (2 items) | partial | 3 (0) | – | MSFT 10-K 2026-06-30, MSFT annual report PDF 2026-06-30, AMD annual report PDF 2025-12-27, AMD 10-K 2025-12-27 | inference lost | 7.76 |
| − AMD annual report PDF 2025-12-27 (`0001193125-26-129106`) (1 items) | partial | 1 (1) | – | MSFT annual report PDF 2026-06-30, MSFT annual report PDF 2026-06-30 | supported claims 2->1 | 7.24 |
| − AMD 10-K 2025-12-27 (`0000002488-26-000018`) (1 items) | partial | 4 (0) | – | MSFT annual report PDF 2026-06-30, MSFT annual report PDF 2026-06-30, MSFT 10-K 2026-06-30 | inference lost | 8.8 |

**Verdict:** depends on the combination

<details><summary>control: supported claims</summary>

- (inference) Microsoft has a long-term strategic partnership with OpenAI that was extended in October 2025 and April 2026, with Microsoft holding a 25% equity interest and recording $24.1 billion in revenue from commercial arrangements with OpenAI for fiscal year 2026. — E1, E5, E6, E7 [0001193125-26-436149, 0001193125-26-323660, 0001193125-26-427876]
- (inference) AMD has a product purchase agreement with OpenAI to deploy 6 gigawatts of AMD GPUs, with the first gigawatt deployed in October 2025. — E3, E8 [0001193125-26-129106, 0000002488-26-000018]

</details>

<details><summary>− 0001193125-26-436149: supported claims</summary>

- (fact) AMD entered a product purchase agreement with OpenAI in October 2025 to deploy 6 gigawatts of AMD GPUs — E3, E8 [0001193125-26-129106, 0000002488-26-000018]
- (fact) Microsoft receives revenue-sharing payments from OpenAI and holds rights to OpenAI's intellectual property — E2, E5, E6 [0001193125-26-427876, 0001193125-26-323660]

</details>

<details><summary>− 0001193125-26-323660: supported claims</summary>

- (fact) AMD entered into a product purchase agreement with OpenAI in October 2025 to deploy 6 gigawatts of AMD GPUs, with the first gigawatt powered by AMD Instinct MI450 series products. — E3, E8 [0001193125-26-129106, 0000002488-26-000018]

</details>

<details><summary>− 0001193125-26-427876: supported claims</summary>

- (fact) Microsoft is a major investor in OpenAI and will continue to receive revenue-sharing payments — E5, E7 [0001193125-26-323660, 0001193125-26-436149]
- (fact) AMD entered into a product purchase agreement with OpenAI in October 2025 to deploy 6 gigawatts of AMD GPUs — E3, E8 [0001193125-26-129106, 0000002488-26-000018]
- (fact) The deployment of the first gigawatt of capacity powered by AMD Instinct MI450 series products occurred in October 2025 — E3, E8 [0001193125-26-129106, 0000002488-26-000018]

</details>

<details><summary>− 0001193125-26-129106: supported claims</summary>

- (inference) The partnership is a long-term strategic partnership with an approximate 25% equity interest, extending through October 2025 and April 2026, with revenue of $24.1 billion and accounts receivable of $6.0 billion for fiscal year 2026. — E1, E6 [0001193125-26-436149, 0001193125-26-427876]

</details>

<details><summary>− 0000002488-26-000018: supported claims</summary>

- (fact) Microsoft holds a 25% equity interest in OpenAI — E1, E6 [0001193125-26-436149, 0001193125-26-427876]
- (fact) Microsoft recorded $24.1 billion in revenue from commercial arrangements with OpenAI for fiscal year 2026 — E1, E6 [0001193125-26-436149, 0001193125-26-427876]
- (fact) Microsoft had $6.0 billion in accounts receivable from OpenAI as of June 30, 2026 — E1, E6 [0001193125-26-436149, 0001193125-26-427876]
- (fact) Microsoft is a major investor in OpenAI and receives revenue-sharing payments — E5, E6, E7 [0001193125-26-323660, 0001193125-26-427876, 0001193125-26-436149]

</details>

### q15: Which companies say they use Samsung to manufacture their chips?

Documents cited in run1: NVDA 10-K 2025-01-26 (`0001045810-25-000023`) E1; NVDA 10-K 2026-01-25 (`0001045810-26-000021`) E5

| run | decision | supported (inferences) | gaps | documents cited | lost vs control | latency s |
|---|---|---|---|---|---|---|
| control | partial | 1 (0) | – | NVDA 10-K 2025-01-26, NVDA 10-K 2026-01-25 | – | 5.1 |
| − NVDA 10-K 2025-01-26 (`0001045810-25-000023`) (3 items) | abstain | 0 (0) | – | – | abstain; supported claims 1->0 | 6.08 |
| − NVDA 10-K 2026-01-25 (`0001045810-26-000021`) (1 items) | partial | 1 (0) | – | NVDA 10-K 2025-01-26 | **nothing** | 5.05 |

**Verdict:** survives removal of NVDA 10-K 2026-01-25 (`0001045810-26-000021`)

<details><summary>control: supported claims</summary>

- (fact) NVDA uses Samsung to manufacture their chips — E1, E5 [0001045810-25-000023, 0001045810-26-000021]

</details>

<details><summary>− 0001045810-25-000023: supported claims</summary>


</details>

<details><summary>− 0001045810-26-000021: supported claims</summary>

- (fact) NVDA uses Samsung to manufacture their chips — E1, E2 [0001045810-25-000023]

</details>

### q16: Compare NVIDIA's and AMD's revenue in their most recent quarters.

Documents cited in run1: NVDA 10-Q 2026-10-25 (`0001045810-26-000101`) E1,E3,E5,E9; AMD 10-Q 2026-09-26 (`0000002488-26-000191`) E7,E10

| run | decision | supported (inferences) | gaps | documents cited | lost vs control | latency s |
|---|---|---|---|---|---|---|
| control | partial | 2 (0) | no supported comparison | NVDA 10-Q 2026-10-25, AMD 10-Q 2026-09-26 | – | 10.14 |
| − NVDA 10-Q 2026-10-25 (`0001045810-26-000101`) (8 items) | partial | 1 (0) | no supported claim for NVDA; no supported comparison | AMD 10-Q 2026-09-26 | supported claims 2->1; new gap: no supported claim for NVDA | 4.63 |
| − AMD 10-Q 2026-09-26 (`0000002488-26-000191`) (2 items) | abstain | 0 (0) | no supported claim for NVDA; no supported claim for AMD; no supported comparison | – | abstain; supported claims 2->0; new gap: no supported claim for NVDA; no supported claim for AMD | 4.49 |

**Verdict:** depends on the combination — control differs from run1: decision: run1 accept vs control partial; n_supported: run1 3 vs control 2; n_inferences: run1 1 vs control 0

<details><summary>control: supported claims</summary>

- (fact) NVIDIA's revenue for the quarter ended October 25, 2026 was $115,844 million — E1, E3, E4, E5, E6, E8, E9 [0001045810-26-000101]
- (fact) AMD's revenue for the quarter ended September 26, 2026 was $13,377 million — E7, E10 [0000002488-26-000191]

</details>

<details><summary>− 0001045810-26-000101: supported claims</summary>

- (fact) AMD's total net revenue for the quarter ended September 26, 2026 was $13,377 million. — E7 [0000002488-26-000191]

</details>

<details><summary>− 0000002488-26-000191: supported claims</summary>


</details>

### q21: Is Apple's 'Other non-current assets' for September 27, 2025 the same in the FY2025 10-K and the June 2026 10-Q?

Documents cited in run1: AAPL 10-K 2025-09-27 (`0000320193-25-000079`) E3; AAPL 10-Q 2026-06-27 (`0000320193-26-000020`) E1

| run | decision | supported (inferences) | gaps | documents cited | lost vs control | latency s |
|---|---|---|---|---|---|---|
| control | partial | 1 (0) | – | AAPL 10-K 2025-09-27 | – | 6.89 |
| − AAPL 10-K 2025-09-27 (`0000320193-25-000079`) (3 items) | abstain | 0 (0) | no supported claim for AAPL | – | abstain; supported claims 1->0; new gap: no supported claim for AAPL | 9.44 |
| − AAPL 10-Q 2026-06-27 (`0000320193-26-000020`) (3 items) | partial | 2 (1) | – | AAPL 10-K 2025-09-27, 0000320193-26-000018 | **nothing** | 6.5 |

**Verdict:** survives removal of AAPL 10-Q 2026-06-27 (`0000320193-26-000020`) — control differs from run1: n_supported: run1 2 vs control 1; n_inferences: run1 1 vs control 0; documents cited: run1 2 vs control 1

<details><summary>control: supported claims</summary>

- (fact) Apple's 'Other non-current assets' for September 27, 2025 is $83,727 million in the FY2025 10-K — E3 [0000320193-25-000079]

</details>

<details><summary>− 0000320193-25-000079: supported claims</summary>


</details>

<details><summary>− 0000320193-26-000020: supported claims</summary>

- (fact) Apple's 'Other non-current assets' for September 27, 2025 is $83,727 million in the FY2025 10-K — E2 [0000320193-25-000079]
- (inference) The values are not the same — E2, E7 [0000320193-25-000079, 0000320193-26-000018]

</details>

### q22: Does NVIDIA's Q3 FY2027 press release revenue agree with the 10-Q for the same quarter?

Documents cited in run1: NVDA 10-Q 2026-10-25 (`0001045810-26-000101`) E1,E2,E3,E4,E5,E6,E7,E8,E9,E10,E12; NVDA 10-Q 2026-07-26 (`0001045810-26-000075`) E11; NVDA 8-K 2026-11-17 (`0001045810-26-000088`) E13

| run | decision | supported (inferences) | gaps | documents cited | lost vs control | latency s |
|---|---|---|---|---|---|---|
| control | partial | 2 (1) | – | NVDA 10-Q 2026-10-25, NVDA 10-Q 2026-07-26, NVDA 8-K 2026-11-17 | – | 11.14 |
| − NVDA 10-Q 2026-10-25 (`0001045810-26-000101`) (11 items) | partial | 2 (1) | – | NVDA 10-Q 2026-07-26, NVDA 8-K 2026-11-17 | **nothing** | 7.18 |
| − NVDA 10-Q 2026-07-26 (`0001045810-26-000075`) (1 items) | partial | 1 (0) | – | NVDA 10-Q 2026-10-25, NVDA 8-K 2026-11-17 | supported claims 2->1; inference lost | 10.18 |
| − NVDA 8-K 2026-11-17 (`0001045810-26-000088`) (1 items) | accept | 1 (0) | – | NVDA 10-Q 2026-10-25 | supported claims 2->1; inference lost | 6.84 |

**Verdict:** survives removal of NVDA 10-Q 2026-10-25 (`0001045810-26-000101`)

<details><summary>control: supported claims</summary>

- (fact) The 10-Q for Q3 FY2027 (period ending October 25, 2026) reports revenue of $115,844 million. — E1, E2, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12 [0001045810-26-000101, 0001045810-26-000075]
- (inference) The revenue figures from the press release and the 10-Q agree at $115.8 billion (or $115,844 million). — E13, E1 [0001045810-26-000088, 0001045810-26-000101]

</details>

<details><summary>− 0001045810-26-000101: supported claims</summary>

- (fact) The 10-Q reports revenue of $96,221 million for the quarter ended July 26, 2026. — E11 [0001045810-26-000075]
- (inference) The press release revenue ($115.8 billion) does not match the 10-Q revenue ($96.221 billion) for the same quarter. — E11, E13 [0001045810-26-000075, 0001045810-26-000088]

</details>

<details><summary>− 0001045810-26-000075: supported claims</summary>

- (fact) The 10-Q reports revenue of $115,844 million for the quarter ended October 25, 2026 (Q3 FY2027). — E1, E2, E3, E4, E5, E6, E7, E8, E9, E10, E12, E13 [0001045810-26-000101, 0001045810-26-000088]

</details>

<details><summary>− 0001045810-26-000088: supported claims</summary>

- (fact) The 10-Q for the period ending October 25, 2026 (Q3 FY2027) reports revenue of $115,844 million. — E1, E3, E7, E8, E9, E10 [0001045810-26-000101]

</details>

### q23: Microsoft's earnings release says Agents and Infra revenue grew 25%. Does the 10-Q segment note support that?

Documents cited in run1: MSFT 10-Q 2026-09-30 (`0001193125-26-436133`) E4; MSFT 8-K 2026-10-28 (`0001193125-26-436122`) E7

| run | decision | supported (inferences) | gaps | documents cited | lost vs control | latency s |
|---|---|---|---|---|---|---|
| control | accept | 1 (0) | – | MSFT 10-Q 2026-09-30, MSFT 8-K 2026-10-28 | – | 5.81 |
| − MSFT 10-Q 2026-09-30 (`0001193125-26-436133`) (2 items) | abstain | 0 (0) | no supported claim for MSFT | – | abstain; supported claims 1->0; new gap: no supported claim for MSFT | 5.14 |
| − MSFT 8-K 2026-10-28 (`0001193125-26-436122`) (2 items) | accept | 1 (0) | – | MSFT 10-Q 2026-09-30 | **nothing** | 5.13 |

**Verdict:** survives removal of MSFT 8-K 2026-10-28 (`0001193125-26-436122`)

<details><summary>control: supported claims</summary>

- (fact) Agents and Infra revenue grew 25% in the quarter ended September 30, 2026 — E4, E7 [0001193125-26-436133, 0001193125-26-436122]

</details>

<details><summary>− 0001193125-26-436133: supported claims</summary>


</details>

<details><summary>− 0001193125-26-436122: supported claims</summary>

- (fact) Agents and Infra revenue grew 25% for the period ending September 30, 2026 — E4 [0001193125-26-436133]

</details>

### q27: Microsoft 10-K, Item 1B 'Unresolved Staff Comments': anything still open?

Documents cited in run1: MSFT 10-K 2025-06-30 (`0000950170-25-100235`) E2; MSFT 10-K 2026-06-30 (`0001193125-26-323660`) E1

| run | decision | supported (inferences) | gaps | documents cited | lost vs control | latency s |
|---|---|---|---|---|---|---|
| control | partial | 2 (0) | – | MSFT 10-K 2025-06-30, MSFT 10-K 2026-06-30 | – | 7.31 |
| − MSFT 10-K 2025-06-30 (`0000950170-25-100235`) (4 items) | accept | 1 (0) | – | MSFT 10-K 2026-06-30 | supported claims 2->1 | 4.45 |
| − MSFT 10-K 2026-06-30 (`0001193125-26-323660`) (4 items) | abstain | 0 (0) | no supported claim for MSFT | – | abstain; supported claims 2->0; new gap: no supported claim for MSFT | 4.13 |

**Verdict:** depends on the combination

<details><summary>control: supported claims</summary>

- (fact) Microsoft has received no written comments regarding periodic or current reports from the SEC staff that were issued 180 days or more preceding the end of their fiscal year 2025 that remain unresolved. — E2 [0000950170-25-100235]
- (fact) Microsoft has received no written comments regarding periodic or current reports from the SEC staff that were issued 180 days or more preceding the end of their fiscal year 2026 that remain unresolved. — E1 [0001193125-26-323660]

</details>

<details><summary>− 0000950170-25-100235: supported claims</summary>

- (fact) Microsoft has received no written comments regarding their periodic or current reports from the SEC staff that were issued 180 days or more preceding the end of their fiscal year 2026 that remain unresolved — E1 [0001193125-26-323660]

</details>

<details><summary>− 0001193125-26-323660: supported claims</summary>


</details>

### q29: What happens to Apple's cut if app makers start selling directly to users instead of through its store?

Documents cited in run1: AAPL 10-K 2025-09-27 (`0000320193-25-000079`) E3; AAPL 10-K 2026-09-26 (`0000320193-26-000026`) E4,E6; AAPL annual report PDF 2026-09-26 (`AAPL_FY2026_10K.pdf`) E7; AAPL 10-Q 2026-06-27 (`0000320193-26-000020`) E8

| run | decision | supported (inferences) | gaps | documents cited | lost vs control | latency s |
|---|---|---|---|---|---|---|
| control | accept | 1 (1) | – | AAPL 10-K 2025-09-27, AAPL 10-K 2026-09-26, AAPL annual report PDF 2026-09-26, AAPL 10-Q 2026-06-27 | – | 5.84 |
| − AAPL 10-K 2025-09-27 (`0000320193-25-000079`) (1 items) | accept | 1 (1) | – | AAPL 10-K 2026-09-26, AAPL annual report PDF 2026-09-26 | **nothing** | 5.61 |
| − AAPL 10-K 2026-09-26 (`0000320193-26-000026`) (3 items) | abstain | 0 (0) | no supported claim for AAPL | – | abstain; supported claims 1->0; inference lost; new gap: no supported claim for AAPL | 4.42 |
| − AAPL annual report PDF 2026-09-26 (`AAPL_FY2026_10K.pdf`) (1 items) | partial | 1 (1) | – | AAPL 10-K 2026-09-26, AAPL 10-Q 2026-06-27 | **nothing** | 5.92 |
| − AAPL 10-Q 2026-06-27 (`0000320193-26-000020`) (3 items) | accept | 1 (0) | – | AAPL 10-K 2026-09-26, AAPL annual report PDF 2026-09-26 | inference lost | 4.57 |

**Verdict:** survives removal of AAPL 10-K 2025-09-27 (`0000320193-25-000079`), AAPL annual report PDF 2026-09-26 (`AAPL_FY2026_10K.pdf`)

<details><summary>control: supported claims</summary>

- (inference) Apple's cut (commission) on app sales would decrease or potentially be eliminated if app makers start selling directly to users outside the App Store — E3, E4, E6, E7, E8 [0000320193-25-000079, 0000320193-26-000026, AAPL_FY2026_10K.pdf, 0000320193-26-000020]

</details>

<details><summary>− 0000320193-25-000079: supported claims</summary>

- (inference) Apple's cut (commission) on app sales may decrease or be eliminated if app makers start selling directly to users outside the App Store — E6, E7 [0000320193-26-000026, AAPL_FY2026_10K.pdf]

</details>

<details><summary>− 0000320193-26-000026: supported claims</summary>


</details>

<details><summary>− AAPL_FY2026_10K.pdf: supported claims</summary>

- (inference) Apple's cut (commission) on app sales would decrease or potentially be eliminated if app makers start selling directly to users outside the App Store — E6, E8 [0000320193-26-000026, 0000320193-26-000020]

</details>

<details><summary>− 0000320193-26-000020: supported claims</summary>

- (fact) Apple's cut (commission) on app sales would decrease or potentially disappear if app makers sell directly to users outside the App Store — E6, E7 [0000320193-26-000026, AAPL_FY2026_10K.pdf]

</details>

### q31: how could a warming climate hit AMD's business

Documents cited in run1: AMD 10-Q 2026-03-28 (`0000002488-26-000076`) E1; AMD annual report PDF 2025-12-27 (`0001193125-26-129106`) E2; AMD 10-K 2025-12-27 (`0000002488-26-000018`) E3; AMD 10-K 2024-12-28 (`0000002488-25-000012`) E4; AMD 8-K 2026-05-05 (`0000002488-26-000072`) E5; AMD 8-K 2026-11-03 (`0000002488-26-000188`) E6; AMD 8-K 2026-08-04 (`0000002488-26-000121`) E7; AMD 8-K 2026-02-03 (`0000002488-26-000014`) E8

| run | decision | supported (inferences) | gaps | documents cited | lost vs control | latency s |
|---|---|---|---|---|---|---|
| control | partial | 3 (0) | – | AMD 10-Q 2026-03-28, AMD annual report PDF 2025-12-27, AMD 10-K 2025-12-27, AMD 10-K 2024-12-28, AMD 8-K 2026-05-05, AMD 8-K 2026-11-03, AMD 8-K 2026-08-04, AMD 8-K 2026-02-03 | – | 8.45 |
| − AMD 10-Q 2026-03-28 (`0000002488-26-000076`) (1 items) | accept | 3 (1) | – | AMD annual report PDF 2025-12-27, AMD 10-K 2025-12-27, AMD 10-K 2024-12-28, AMD 8-K 2026-05-05, AMD 8-K 2026-11-03, AMD 8-K 2026-08-04, AMD 8-K 2026-02-03 | **nothing** | 6.47 |
| − AMD annual report PDF 2025-12-27 (`0001193125-26-129106`) (1 items) | partial | 1 (0) | – | AMD 10-Q 2026-03-28, AMD 10-K 2025-12-27, AMD 10-K 2024-12-28 | supported claims 3->1 | 6.76 |
| − AMD 10-K 2025-12-27 (`0000002488-26-000018`) (1 items) | partial | 1 (0) | – | AMD 10-Q 2026-03-28, AMD annual report PDF 2025-12-27, AMD 10-K 2024-12-28 | supported claims 3->1 | 5.81 |
| − AMD 10-K 2024-12-28 (`0000002488-25-000012`) (1 items) | partial | 1 (0) | – | AMD 10-Q 2026-03-28, AMD annual report PDF 2025-12-27, AMD 10-K 2025-12-27 | supported claims 3->1 | 5.49 |
| − AMD 8-K 2026-05-05 (`0000002488-26-000072`) (1 items) | partial | 1 (0) | – | AMD 10-Q 2026-03-28, AMD annual report PDF 2025-12-27, AMD 10-K 2025-12-27, AMD 10-K 2024-12-28, AMD 8-K 2026-11-03, AMD 8-K 2026-08-04, AMD 8-K 2026-02-03 | supported claims 3->1 | 8.32 |
| − AMD 8-K 2026-11-03 (`0000002488-26-000188`) (1 items) | partial | 2 (1) | – | AMD 10-Q 2026-03-28, AMD annual report PDF 2025-12-27, AMD 10-K 2025-12-27, AMD 10-K 2024-12-28, AMD 8-K 2026-05-05, AMD 8-K 2026-08-04, AMD 8-K 2026-02-03 | supported claims 3->2 | 6.86 |
| − AMD 8-K 2026-08-04 (`0000002488-26-000121`) (1 items) | accept | 3 (0) | – | AMD 10-Q 2026-03-28, AMD annual report PDF 2025-12-27, AMD 10-K 2025-12-27, AMD 10-K 2024-12-28 | **nothing** | 6.4 |
| − AMD 8-K 2026-02-03 (`0000002488-26-000014`) (1 items) | partial | 2 (0) | – | AMD 10-Q 2026-03-28, AMD annual report PDF 2025-12-27, AMD 10-K 2025-12-27, AMD 10-K 2024-12-28, AMD 8-K 2026-05-05, AMD 8-K 2026-11-03, AMD 8-K 2026-08-04 | supported claims 3->2 | 8.44 |

**Verdict:** survives removal of AMD 10-Q 2026-03-28 (`0000002488-26-000076`), AMD 8-K 2026-08-04 (`0000002488-26-000121`)

<details><summary>control: supported claims</summary>

- (fact) Climate change may adversely affect AMD's business and that of its suppliers and customers. — E1, E2, E3, E4, E5, E6, E7, E8 [0000002488-26-000076, 0001193125-26-129106, 0000002488-26-000018, 0000002488-25-000012, 0000002488-26-000072, 0000002488-26-000188, 0000002488-26-000121, 0000002488-26-000014]
- (fact) AMD's headquarters and some operations are located in areas susceptible to natural disasters including earthquakes, tsunamis, wildfires, extreme storms, flooding, extreme heat, drought, freezing, tropical cyclones. — E1, E2, E3, E4, E5, E6, E7, E8 [0000002488-26-000076, 0001193125-26-129106, 0000002488-26-000018, 0000002488-25-000012, 0000002488-26-000072, 0000002488-26-000188, 0000002488-26-000121, 0000002488-26-000014]
- (fact) Water and energy availability and reliability in regions where AMD has facilities and suppliers/customers operate is important to AMD's business. — E1, E2, E3, E4, E5, E6, E7, E8 [0000002488-26-000076, 0001193125-26-129106, 0000002488-26-000018, 0000002488-25-000012, 0000002488-26-000072, 0000002488-26-000188, 0000002488-26-000121, 0000002488-26-000014]

</details>

<details><summary>− 0000002488-26-000076: supported claims</summary>

- (fact) Climate change may adversely affect AMD's business, suppliers, and customers through natural disasters and climate-related events. — E2, E3, E4, E5, E6, E7, E8 [0001193125-26-129106, 0000002488-26-000018, 0000002488-25-000012, 0000002488-26-000072, 0000002488-26-000188, 0000002488-26-000121, 0000002488-26-000014]
- (fact) Water and energy availability in regions where AMD has facilities and suppliers operate is critical to AMD's business. — E2, E3, E4 [0001193125-26-129106, 0000002488-26-000018, 0000002488-25-000012]
- (inference) Increasing frequency and severity of natural disasters could disrupt AMD's operations and those of suppliers and customers. — E2, E3, E4 [0001193125-26-129106, 0000002488-26-000018, 0000002488-25-000012]

</details>

<details><summary>− 0001193125-26-129106: supported claims</summary>

- (fact) Climate change may adversely affect AMD's business, as well as that of its suppliers and customers. — E1, E3, E4 [0000002488-26-000076, 0000002488-26-000018, 0000002488-25-000012]

</details>

<details><summary>− 0000002488-26-000018: supported claims</summary>

- (fact) Climate change may adversely affect AMD's business, suppliers, and customers through increasing frequency and severity of natural disasters. — E1, E2, E4 [0000002488-26-000076, 0001193125-26-129106, 0000002488-25-000012]

</details>

<details><summary>− 0000002488-25-000012: supported claims</summary>

- (fact) Climate change may adversely affect AMD's business, as well as that of its suppliers and customers. — E1, E2, E3 [0000002488-26-000076, 0001193125-26-129106, 0000002488-26-000018]

</details>

<details><summary>− 0000002488-26-000072: supported claims</summary>

- (fact) Water and energy availability in regions where AMD has facilities and suppliers/customers is important to their business — E1, E2, E3, E4, E6, E7, E8 [0000002488-26-000076, 0001193125-26-129106, 0000002488-26-000018, 0000002488-25-000012, 0000002488-26-000188, 0000002488-26-000121, 0000002488-26-000014]

</details>

<details><summary>− 0000002488-26-000188: supported claims</summary>

- (fact) AMD's headquarters and some operations are in regions susceptible to earthquakes, tsunamis, wildfires, extreme storms, flooding, extreme heat, drought, freezing, and tropical cyclones — E1, E2, E3, E4, E5, E7, E8 [0000002488-26-000076, 0001193125-26-129106, 0000002488-26-000018, 0000002488-25-000012, 0000002488-26-000072, 0000002488-26-000121, 0000002488-26-000014]
- (inference) Climate change may adversely affect AMD's business by disrupting operations and supply chains through natural disasters — E1, E2, E3, E4, E5, E7, E8 [0000002488-26-000076, 0001193125-26-129106, 0000002488-26-000018, 0000002488-25-000012, 0000002488-26-000072, 0000002488-26-000121, 0000002488-26-000014]

</details>

<details><summary>− 0000002488-26-000121: supported claims</summary>

- (fact) Climate change may adversely affect AMD's business, as well as that of its suppliers and customers through increasing frequency and severity of natural disasters. — E1, E2, E3, E4 [0000002488-26-000076, 0001193125-26-129106, 0000002488-26-000018, 0000002488-25-000012]
- (fact) AMD's headquarters and some operations are located in regions susceptible to earthquakes, tsunamis, wildfires, extreme storms, flooding, extreme heat, drought, freezing, and tropical cyclones. — E1, E2, E3, E4 [0000002488-26-000076, 0001193125-26-129106, 0000002488-26-000018, 0000002488-25-000012]
- (fact) Water and energy availability in regions where AMD has facilities or suppliers/customers operate is critical to AMD's business. — E1, E2, E3, E4 [0000002488-26-000076, 0001193125-26-129106, 0000002488-26-000018, 0000002488-25-000012]

</details>

<details><summary>− 0000002488-26-000014: supported claims</summary>

- (fact) Climate change may adversely affect AMD's business, as well as that of its suppliers and customers. — E1, E2, E3, E4, E5, E6, E7 [0000002488-26-000076, 0001193125-26-129106, 0000002488-26-000018, 0000002488-25-000012, 0000002488-26-000072, 0000002488-26-000188, 0000002488-26-000121]
- (fact) Water and energy availability and reliability in regions where AMD has facilities and suppliers/customers operate is important to AMD's business. — E1, E2, E3, E4, E5, E6, E7 [0000002488-26-000076, 0001193125-26-129106, 0000002488-26-000018, 0000002488-25-000012, 0000002488-26-000072, 0000002488-26-000188, 0000002488-26-000121]

</details>

### q33: Total cash Apple handed shareholders as dividends and dividend equivalents in its 2026 fiscal year?

Documents cited in run1: AAPL 10-K 2026-09-26 (`0000320193-26-000026`) E1; AAPL annual report PDF 2026-09-26 (`AAPL_FY2026_10K.pdf`) E5

| run | decision | supported (inferences) | gaps | documents cited | lost vs control | latency s |
|---|---|---|---|---|---|---|
| control | accept | 1 (0) | – | AAPL 10-K 2026-09-26 | – | 5.97 |
| − AAPL 10-K 2026-09-26 (`0000320193-26-000026`) (5 items) | abstain | 0 (0) | no supported claim for AAPL | – | abstain; supported claims 1->0; new gap: no supported claim for AAPL | 4.75 |
| − AAPL annual report PDF 2026-09-26 (`AAPL_FY2026_10K.pdf`) (1 items) | accept | 1 (0) | – | AAPL 10-K 2026-09-26 | **nothing** | 5.52 |

**Verdict:** survives removal of AAPL annual report PDF 2026-09-26 (`AAPL_FY2026_10K.pdf`) — control differs from run1: documents cited: run1 2 vs control 1

<details><summary>control: supported claims</summary>

- (fact) Apple paid $15.7 billion in dividends and dividend equivalents during its 2026 fiscal year. — E11 [0000320193-26-000026]

</details>

<details><summary>− 0000320193-26-000026: supported claims</summary>


</details>

<details><summary>− AAPL_FY2026_10K.pdf: supported claims</summary>

- (fact) The total cash Apple handed shareholders as dividends and dividend equivalents in its 2026 fiscal year was $15,704 million — E11 [0000320193-26-000026]

</details>

### q40: Did Microsoft spend less on buybacks in the September 2026 quarter than in an average quarter of fiscal 2026?

Documents cited in run1: MSFT 10-Q 2026-09-30 (`0001193125-26-436133`) E9; MSFT 10-K 2026-06-30 (`0001193125-26-323660`) E10

| run | decision | supported (inferences) | gaps | documents cited | lost vs control | latency s |
|---|---|---|---|---|---|---|
| control | accept | 3 (1) | – | MSFT 10-Q 2026-09-30, MSFT 10-K 2026-06-30 | – | 7.3 |
| − MSFT 10-Q 2026-09-30 (`0001193125-26-436133`) (4 items) | partial | 1 (0) | no supported comparison | MSFT 10-K 2026-06-30 | supported claims 3->1; inference lost; new gap: no supported comparison | 6.32 |
| − MSFT 10-K 2026-06-30 (`0001193125-26-323660`) (3 items) | partial | 1 (0) | no supported comparison | MSFT 10-Q 2026-09-30 | supported claims 3->1; inference lost; new gap: no supported comparison | 5.51 |

**Verdict:** depends on the combination

<details><summary>control: supported claims</summary>

- (fact) Microsoft spent $4,379 million on buybacks in the September 2026 quarter — E9 [0001193125-26-436133]
- (fact) Microsoft spent $22,271 million on buybacks in the fiscal year 2026 average quarter — E10 [0001193125-26-323660]
- (inference) The September 2026 quarter buyback spending ($4,379 million) is less than the fiscal year 2026 average quarter buyback spending ($22,271 million) — E9, E10 [0001193125-26-436133, 0001193125-26-323660]

</details>

<details><summary>− 0001193125-26-436133: supported claims</summary>

- (fact) Microsoft spent $17,254 million on buybacks in an average quarter of fiscal 2026 — E2 [0001193125-26-323660]

</details>

<details><summary>− 0001193125-26-323660: supported claims</summary>

- (fact) Microsoft spent $4,379 million on buybacks in the September 2026 quarter — E9 [0001193125-26-436133]

</details>

### q43: Are Intel's restructuring and other charges for January to September 2026 bigger than its whole-year 2025 figure?

Documents cited in run1: INTC 10-Q 2026-09-26 (`0000050863-26-000191`) E2; INTC 10-K 2025-12-27 (`0000050863-26-000011`) E6

| run | decision | supported (inferences) | gaps | documents cited | lost vs control | latency s |
|---|---|---|---|---|---|---|
| control | accept | 3 (1) | – | INTC 10-Q 2026-09-26, INTC 10-K 2025-12-27 | – | 7.72 |
| − INTC 10-Q 2026-09-26 (`0000050863-26-000191`) (5 items) | abstain | 0 (0) | – | – | abstain; supported claims 3->0; inference lost | 4.71 |
| − INTC 10-K 2025-12-27 (`0000050863-26-000011`) (3 items) | accept | 3 (1) | – | INTC 10-Q 2026-09-26, 0000050863-25-000179 | **nothing** | 6.26 |

**Verdict:** survives removal of INTC 10-K 2025-12-27 (`0000050863-26-000011`)

<details><summary>control: supported claims</summary>

- (fact) Intel's restructuring and other charges for January to September 2026 are $3,969 million — E2 [0000050863-26-000191]
- (fact) Intel's whole-year 2025 restructuring and other charges are $2,200 million — E6 [0000050863-26-000011]
- (inference) Intel's restructuring and other charges for January to September 2026 ($3,969 million) are bigger than its whole-year 2025 figure ($2,200 million) — E2, E6 [0000050863-26-000191, 0000050863-26-000011]

</details>

<details><summary>− 0000050863-26-000191: supported claims</summary>


</details>

<details><summary>− 0000050863-26-000011: supported claims</summary>

- (fact) The restructuring and other charges for January to September 2026 are $3,969 million. — E2 [0000050863-26-000191]
- (fact) Intel's whole-year 2025 restructuring and other charges are $2,200 million. — E4, E5, E7 [0000050863-25-000179, 0000050863-26-000191]
- (inference) The restructuring and other charges for January to September 2026 ($3,969 million) are bigger than Intel's whole-year 2025 figure ($2,200 million). — E2, E4, E5, E7 [0000050863-26-000191, 0000050863-25-000179]

</details>

### q45: Unit shipments or pricing: which drove AMD's 2025 Client processor growth, and do the original 10-K and the 10-K/A disagree?

Documents cited in run1: AMD 10-K/A 2025-12-27 (`0000002488-26-000021`) E1,E8; AMD 10-K 2025-12-27 (`0000002488-26-000018`) E2,E5

| run | decision | supported (inferences) | gaps | documents cited | lost vs control | latency s |
|---|---|---|---|---|---|---|
| control | partial | 2 (0) | – | AMD 10-K/A 2025-12-27, AMD 10-K 2025-12-27 | – | 12.1 |
| − AMD 10-K/A 2025-12-27 (`0000002488-26-000021`) (3 items) | partial | 1 (1) | – | 0001193125-26-129106, AMD 10-K 2025-12-27 | supported claims 2->1 | 5.92 |
| − AMD 10-K 2025-12-27 (`0000002488-26-000018`) (2 items) | partial | 2 (0) | – | AMD 10-K/A 2025-12-27 | **nothing** | 5.82 |

**Verdict:** survives removal of AMD 10-K 2025-12-27 (`0000002488-26-000018`)

<details><summary>control: supported claims</summary>

- (fact) The original 10-K (E1, E2, E5) stated that Client net revenue increased by 51% in 2025, driven by a 31% increase in unit shipments and a 15% increase in average selling price. — E1, E2, E5 [0000002488-26-000021, 0000002488-26-000018]
- (fact) The 10-K/A (E8) corrected the original 10-K to state that Client net revenue increased by 51% in 2025, driven by a 15% increase in unit shipments and a 31% increase in average selling price. — E8 [0000002488-26-000021]

</details>

<details><summary>− 0000002488-26-000021: supported claims</summary>

- (inference) The 2025 Client processor growth was driven by a 31% increase in unit shipments and a 15% increase in average selling price of processors — E3, E5 [0001193125-26-129106, 0000002488-26-000018]

</details>

<details><summary>− 0000002488-26-000018: supported claims</summary>

- (fact) Unit shipments of AMD Ryzen processors increased by 15% in 2025 — E8 [0000002488-26-000021]
- (fact) Average selling price of AMD Ryzen processors increased by 31% in 2025 — E8 [0000002488-26-000021]

</details>
