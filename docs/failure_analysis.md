# Failure analysis

This document collects what went wrong in the system and in its experiments. It uses only results that already
exist: it ran no new generation or evaluation. Every section says what happened, why, where the evidence is (file
and numbers) and what would fix it. All the samples are small (45 answerable questions, 60 verifier claims, 46
contradiction pairs, 40 relations), so a single question moves a rate by several points.

Official answer run: `eval/answers/qwen3_4b_seed42_run1/` (see `eval/README.md`). The verifier claims come from the
frozen first run `eval/answers/qwen3_4b/`.

---

## 1. Answer errors

**What happened.** Of the 45 answerable questions, 15 answers are correct, 5 are partial, 15 are wrong, and 10 are
wrong abstentions (the system said "not enough evidence" although the filings contain the answer). Human accuracy
is 0.39, and 0.50 on the questions it answered. Multi-hop is the weakest type: 0 of 9 correct
(`eval/answer_report.md`, `eval/answer_human.csv`).

| cause | n | questions | example |
|---|---|---|---|
| Wrong abstention | 10 | mq01, q26, q28, q32, q35, q37, q38, q39, q41, q47 | q47: the draft said "$3.3 billion is backed by the 10-Q: net income attributable to Intel $3,320 million". That is the gold answer, but the verifier dropped the claim and the system abstained |
| Wrong period | 5 | mq03, mq04, q36, q40, q44 | q40: gives Microsoft's full-year FY2026 buybacks ($22,271M) as the "average quarter" (should be about $5,568M) |
| Wrong company or metric | 3 | q05, q06, q43 | q43: Intel's restructuring charge for Jan–Sep 2026 is taken from the cash-flow add-back line ($3,969M), not the restructuring note ($4,294M) |
| Stale number | 2 | q01, q02 | q02: NVIDIA has 36,000 employees according to the FY2025 10-K. The question asks for the FY2026 10-K, which says 42,000 |
| Incomplete / does not answer | 5 | q07, mq02, q30, q42, q46 | q46: says the Microsoft figure changed but not why. The $4,720M reclassification is missing |
| Partial: a company missing | 3 | q13, q14, q15 | q14: a list of companies that name a supplier is missing NVIDIA |

**Why.**

- **Wrong abstention.** In 9 of the 10 the abstention comes from the verifier, not the model. Only q38's model
  abstained by itself (decision reasons in the run1 JSON files). In q32, q37, q39 and q47 the model's draft is
  correct. Those claims are wordings or rounded numbers that the verifier cannot confirm: an "uncertain" verdict
  counts as not supported, and with no supported claim the answer abstains (see section 2, false positives).
- **Wrong period.** Filing tables put several periods side by side (quarter, nine months, prior year). The model
  picks the wrong column or the wrong comparison (year-on-year instead of quarter-on-quarter in mq03). The
  verifier does not catch it, because it checks that the number exists somewhere and that the period is named
  somewhere, never that they belong together (section 2). q40's claim is exactly the verifier miss R26.
- **Wrong metric.** Filings repeat a similar quantity under several line items. The model takes the first one that
  looks right.
- **Stale number.** The 10-Ks of two years have nearly the same sections. Retrieval does not prefer the newest
  filing, and the prompt does not tell the model which filing is current.
- **Incomplete.** The verifier checks only the claims the model makes. Nothing checks whether every part of the
  question was answered.

**What would fix it.** Align number, metric and period in the verifier (section 2). That would catch wrong-period
and wrong-metric claims, and it would let rounded numbers pass. Send "uncertain" non-numeric claims back to the
answer as hedged, not dropped. Prefer the newest filing when the question says "current" or names a fiscal year.
Add a coverage check that the question's sub-parts (each period, each company, the yes/no) are each answered.

---

## 2. Verifier misses

**What happened.** On 60 hand-labelled claims (30 real, 30 with a planted error), the official rule
(uncertain = flagged) gives precision 0.72, recall 0.79 and F1 0.76. It has 8 false negatives (unsupported claims
it passed) and 12 false positives. On the real claims alone precision is 0.40 (`eval/verifier_errors.md`).

The 8 misses: 4 planted number errors (S23, S26, S27, S30), 3 planted year errors (S05, S06, S07) and one real
claim (R26). All 8 were passed with the reason "numbers found in the cited evidence".

**Why.**

1. **Values are matched "somewhere".** A claim's number may match any number in any cited text, and its period
   may be found as text anywhere in the cited texts. They do not have to be in the same line, row or column, or
   belong to the same metric.
   - S26: the planted "22% increase" in Microsoft revenue matched "Windows OEM and Devices revenue decreased 22%".
   - S27: the planted $478,585M for Apple's **fiscal 2025** net sales matched $478,834M, which is the **fiscal
     2026** column of the same row (0.05% apart, inside the 0.5% tolerance).
   - S30: the planted $106,121M for the Intelligent Cloud quarter matched $106,265M, a different revenue line in
     the annual-report PDF.
   - S06, S07, S05: the wrong year was "found" in "...Compared with Three Months Ended September 30, 2025", in
     "2024 Restructuring Plan" and in "Our hiring was limited in 2024".
   - R26 (real, the q40 error): $22,271M and "fiscal year 2026" both match. Nothing checks "average quarter".
2. **"10-Q" read as the number 10.** S23 claims NVIDIA's revenue is "9.9 times" AMD's (truth: 8.6). The number
   reader took the "10" in "10-Q 0001045810-26-000101" from the XBRL line, and 9.9 is within the 1% inference
   tolerance of 10. Form names ("10-Q", "10-K", "8-K") are not removed before numbers are read.
3. **The 48-line cap.** NLI and the contradiction check see only the first 48 sentences or lines of the cited
   texts (`MAX_SEGMENTS = 48` in `src/investigator/verification/verifier.py`). The number check reads all of them.
   Counted from the stored evidence: **21 of the 60 claims** cite more than 48 lines (up to 237). For S30 the
   matched line is in E8, which the contradiction check never reads, so it had no lines to score at all. For S26,
   S27 and S06, evidence E3–E9 is never read by NLI.
4. **NLI did not rescue it.** The contradiction score of all 8 misses is at most 0.11, far below the 0.5
   threshold. On table rows such as `Total | $92,279 | $77,673` a sentence-level NLI model has little to work with.
5. **Labels are not checked.** The verifier confirms that a number is in the cited evidence, and that any period
   the claim names appears there. It never checks what the claim *calls* the number. The evidence-dependency test
   (`eval/dependency_test.md`) found three such claims, all passed with "numbers found in the cited evidence":
   - q40: $22,271M is labelled "average quarter" of fiscal 2026, but it is the full fiscal year (XBRL fact
     2025-07-01 to 2026-06-30). The average quarter is about $5,568M. This is R26 again, now reproduced in a new
     run.
   - q43: with the FY2025 10-K removed, "whole-year 2025 restructuring charges $2.2 billion" is taken from the
     Q3-2025 10-Q, where the figure is "YTD 2025" (nine months). The figure happens to equal the full-year one,
     so the conclusion still holds.
   - q22: with the Q3 FY2027 10-Q removed, the model compares the Q3 press release ($115.8bn) with the Q2 10-Q
     ($96,221M, quarter ended 26 July 2026) and concludes "does not match". Each number is in its cited text, and
     the claim even names the July quarter correctly. Nothing checks that the question asked about the *same*
     quarter, so a wrong answer is supported.

The 12 false positives have the opposite cause. 8 are non-numeric claims that are "uncertain" because NLI
entailment is under 0.5, even when the claim is almost a copy of the evidence. R02 scores entailment 0.005 against
AMD's own climate-risk sentence (likely reasons: the source says "we", the claim says "AMD"; long risk sentences).
R20 fails because $3.3 billion vs $3,320M is 0.6% apart, just outside the 0.5% tolerance. The same fixed tolerance
let S27 through at 0.05%: it ignores how precisely a number is written. R08 and R10 are rejected because "fiscal
2025" is not the period of the cited FY2026 10-K, although that 10-K's table has a fiscal 2025 column.

**What would fix it.**

- Check number, metric and period **together** on the same line or table row, and read the period from the
  column header, not from anywhere in the text.
- Strip form names, accession numbers and page numbers before reading numbers.
- Set the tolerance from the precision the number is written in ("$3.3 billion" means 3.25–3.35 billion, while
  "$478,585 million" means exactly that).
- Rank the cited lines by relevance to the claim (number, metric, company) before the cap, or drop the cap for
  claims with a number.
- Check XBRL lines as data (concept, period, value), not with NLI.
- Check the label against the evidence's period length: "quarter" needs a ~3-month period, "whole-year" or
  "fiscal year" a ~12-month one, "YTD"/"nine months" a ~9-month one. For comparison questions, also check that
  both sides have the period the question asks for.

**Evidence redundancy.** Filings repeat themselves: a 10-K and its annual-report PDF, risk factors copied into
every 10-K, 10-Q and 8-K, and press-release numbers that are also in the 10-Q. In the dependency test, 11 of the
18 answers that cite two or more documents could be answered from one of them. Removing a copy cost nothing in
those cases, which is the correct behaviour. Two consequences:
- "Cites N documents" overstates how much evidence was combined, and the app's trace shows the raw count.
- Duplicates take evidence slots (q31 cites 8 AMD filings with the same climate text), and they can produce the
  same claim twice (q27).

Grouping near-duplicate chunks (chunk-level MinHash pairs are already in the `near_duplicates` table) before taking the top k would free those
slots for different evidence.

---

## 3. Contradiction detection failures

**What happened.** On 46 pairs the module (v1, official) is right on 0.935, v2 on 0.957, NLI alone on 0.261
(`docs/ai_usage_log.md`, `eval/contradiction_pairs_draft.csv`). Two pairs stay wrong in both versions, and one false
conflict was seen in a real answer.

- **c33 (gold: recast).** Microsoft's "Net recognized losses on investments and derivatives | 609 | 305 | 196"
  (FY2025 10-K) vs "...| (11,047) | 5,329" (FY2026 10-K). The FY2025 value was recast from 609 to 5,329.
  **Gold: recast; v1 predicted genuine.** "609" has no "$" and no thousands comma, so it isn't read as an amount.
  The module also reads the first column, which in the second row is FY2026 (11,047), not FY2025.
- **c45 (gold: terminology).** "Gaming | 5,508 | 5,621" vs "XBOX | 5,379 | 5,508": the same
  Q1 FY2026 number under a new name. v1 calls it a recast. The module takes the first column of each row (5,508 vs
  5,379, which are two different quarters), so the values seem to differ. The chunks contain no "formerly" or
  "renamed" wording that the v2 terminology rule could find.
- **SG&A false conflict (dev question Q1, Apple).** Two table rows with the same SG&A figures were shown as a
  conflict. No rule fires because the headline amounts are equal, so the pair falls through to NLI. On the two
  rows NLI gives **contradiction 0.77 in one direction and entailment 0.72 in the other**.

**Why.** Table rows are treated as text. The code does not know which column belongs to which period, and NLI is
used on inputs it was not trained for (rows of numbers). NLI is also not symmetric: premise→hypothesis and
hypothesis→premise can give opposite answers, so the result depends on which text happens to come first.

**What would fix it.** Parse table rows with their column headers and compare the values of the same period. Read
bare numbers in table rows as amounts in the table's unit. Equal values for the same metric and period are never a
conflict, so skip NLI for them. Where NLI is still used, run it in both directions and call a conflict only if both
directions agree.

---

## 4. Relation extraction

**What happened.** Precision is **0.175 (7 of 40)** on a random hand-labelled sample: reports 6/35, acquires 1/3,
partners_with 0/2 (`eval/relations_sample.csv`; the counts are in `docs/ai_usage_log.md`). The corpus has 1,911
relations. In 1,428 of them the subject was not found in the sentence and was filled in from the document's
company.

**Why.**

- Table text without "|" (PDFs and cleaned filings) is read as sentences, so numbers next to metric words become
  "reports" relations.
- Bullet fragments are tagged as organisations ("• Expanded"), and so are generic words ("IP", "Company").
- The triggers are too loose: "acquired licenses" and "agreements with our customers" count as acquisitions and
  partnerships.
- Changes are read as totals: "revenue decreased $597 million" becomes revenue = $597M.
- The small spaCy model makes NER mistakes, for example OpenAI tagged as a place.
- Filling the subject from metadata is right for "we", but wrong when the sentence is about another company.

**What would fix it.** Skip table-like lines even without "|" (many numbers, few verbs). Require a proper ORG
(capitalised, not in a stop list) as object. Use tighter triggers ("acquired [ORG]", "completed the acquisition
of"). Reject "reports" when a change word (increased, decreased, by) sits between metric and amount. Use a larger
NER model. For "reports", the XBRL facts table is a better source than text.

---

## 5. Retrieval: multi-step gave no gain

**What happened.** The rule-based decomposition splits 11 of 50 questions. Strict Recall@10 / MRR went from
**0.729 / 0.487** (router + facts) to **0.708 / 0.483** with multi-step. Complete@10 did not change for multi_hop
(0.222), relational (0.714) or contradiction (0.333). Only 3 questions changed, all for the worse: **q32 lost its
evidence**, and mq01 and q43 dropped 1–2 ranks (`docs/ai_usage_log.md`, multi-step entry).

**Why.** q32 asks "What does Microsoft say could happen if it builds more cloud and AI capacity **than** customers
end up needing?". "than" is a comparison word, so the question was split into two halves that are each
meaningless, and neither finds the risk-factor passage. In the questions where splitting was correct, the router
with the facts lookup already found both sides, so there was nothing left to gain. Interleaving the sub-query
results also pushes good chunks down a rank or two (mq01, q43).

**What would fix it.** Split only if each part names its own company or period. "than" between two clauses with
no entity on one side is not a comparison of two things. Keep the original question's results first and add the
sub-query results only for the company or period they are missing.

---

## 6. Requirement G: silent truncation, the warning flaw, Ollama nondeterminism

**What happened.**

- **Silent truncation.** With `num_ctx = 4096` at k = 8, 27 of 50 prompts are longer than the context. Ollama did
  not fail on them: it cut them. 25 prompts report exactly 2,050 prompt tokens, so about half of the evidence
  disappeared. 5 others timed out twice, and four questions produced runaway output (3,489–6,768 tokens). The
  key-number score collapsed to 0.098 (band 0.438–0.468), with 31/45 false abstentions and 96 rejected claims
  (`eval/experiments_g.md`, Part 2).
- **The warning flaw.** The generator warns "prompt may be truncated" when prompt tokens ≥ 95% of num_ctx. It
  fired only twice, because Ollama reports the token count **after** truncation, and 2,050 is far below 95% of
  4,096. The guard measures the wrong number.
- **Ollama nondeterminism.** Ollama updated itself from 0.40.21 to 0.40.22 at 23:33 on 2026-12-12, after the
  official run. Under 0.40.22, seed 42 no longer gives identical output. Two reruns of the unchanged baseline
  matched run1 on only 22/50 answers and differed from each other (16 vs 14 abstentions), with identical prompts
  (q01: 3,167 tokens in both, "led by" vs "run by"). Before the update, run1 and run2 were identical on 50/50.

**Why.** Ollama does not report truncation, and a count taken after the cut cannot reveal it. Reproducibility
depended on an inference server version that was neither pinned nor recorded.

**What would fix it.** Count the prompt tokens **before** sending, with the model's tokenizer or Ollama's tokenize
endpoint, and drop the lowest-ranked evidence until the prompt fits. Treat a reported count that is lower than the
local count as an error. Disable Ollama auto-update, store `ollama --version` in every answer file, and compare
variants against the 3-run noise band, as `eval/experiments_g.md` now does. Note that two k = 12 prompts already
sit within 5% of 8,192.

---

## 7. Unexpected results

### 8B is not better than 4B

**What happened.** qwen3:8b scored 0.396 on the key-number score, below the 4B band (0.438–0.468). It had 13 false
abstentions (band 9–11) and 33 rejected claims (band 15–17). It fits on the GPU (6.2 GB, 7,527 of 8,151 MiB) but
is slower (54.5 vs 79 tok/s, p90 17.3 s) (`eval/experiments_g.md`).

**Abstentions.** 8B abstained on 18 of 50 questions: all 5 unanswerable ones (correct) and 13 answerable ones
(4B run1: 10; band 9–11). The 8B model itself abstained on only one answerable question (q03). The other 12 came
from the verifier finding no supported claim. 6 wrong abstentions are shared with 4B run1 (q26, q28, q35, q37,
q38, q39), and 7 are new to 8B (q03, q15, mq02, mq04, q30, q31, q46). Four of those seven (mq02, mq04, q30, q46)
were wrong answers from 4B anyway, so abstaining there costs 8B nothing on the human score.

**Where 4B scored and 8B did not.** Only 4 questions score lower for 8B (q03, q11, q14, q45). In three of them all
three 4B runs score 1.0 and 8B scores 0, so it is not run-to-run noise. Per-question scores were computed from the
saved answers with the experiments' key-number scorer.

- **q03** ("What percentage of Apple's 2026 net sales came through indirect distribution channels?", gold 60%).
  4B answered "approximately 60% of total net sales" after the retry. 8B abstained by itself: "The evidence does
  not provide the percentage…". 4B's first draft made the same mistake ("the evidence does not provide…") but went
  on to quote the 60% sentence. The retry rescued 4B. 8B abstained outright, so it never retried. *Cause: 8B too
  cautious.*
- **q14** ("Which companies disclose a deal or partnership with OpenAI, and what kind?", key number AMD's 6
  gigawatts). Both models made the same correct AMD claim. The verifier kept 4B's and rejected 8B's: entailment
  0.992, but contradiction 0.67, scored on unrelated lines that only name AMD ("AMD is uniquely positioned to
  deliver across this stack"). *Cause: verifier false positive (the "lines naming the company" fallback of the
  contradiction check), not a model error.*
- **q45** ("Did the original AMD 10-K and the 10-K/A disagree on unit shipments vs pricing?", 31%/15% vs 15%/31%).
  4B gave both versions with the numbers. 8B said both factors drove growth and that the two filings "do not
  disagree". That is wrong, and the verifier correctly removed the claim, which left an answer with no numbers.
  *Cause: a genuine 8B reasoning error.*

So only one of the three is a real 8B mistake. These four drops add up to about 0.12 on the score, more than the
net gap of 0.07, so 8B must score higher than 4B on some other questions (not listed here).

**Why (likely, not tested).** The prompt, the JSON schema and the verifier were developed with 4B outputs. The
verifier rejects claims whose wording or rounding differs from the evidence, and a model that paraphrases more is
punished more. Each variant ran only once, and the score covers 28 questions, so one question is worth 0.036.
Human labels might rank 8B differently.

**What would fix it.** Label the 8B answers by hand, and run 8B three times to get its own noise band. Check
whether its rejections are real errors or verifier false positives.

### The verifier is about as good as NLI alone at detection

**What happened.** On the 60 claims (`eval/verifier_methods.csv`, positive class = unsupported):

| method | P | R | F1 | real claims F1 | planted errors F1 |
|---|---|---|---|---|---|
| verifier (official) | 0.72 | 0.79 | 0.76 | 0.55 | 0.87 |
| NLI entailment < 0.5 alone | 0.69 | 0.90 | 0.78 | 0.48 | 0.95 |
| LLM judge (qwen3:4b asked "supported?") | 1.00 | 0.15 | 0.27 | 0.00 | 0.33 |
| citation present | – | 0.00 | 0.00 | 0.00 | 0.00 |

The rule-based checks add little over plain NLI. They are better on real claims (fewer false alarms) but worse on
planted errors: S23, S26, S27 and S30 were passed because a number matched (section 2), while NLI alone flagged
them for low entailment.

**Why.** "A number matched" overrides low entailment. The number check is loose (section 2), so it lets through
exactly the errors NLI would have caught.

**What would fix it.** The alignment fixes in section 2. Until they exist, a matched number should not overrule a
low entailment score for a fact claim.

### The retry hurt 2 questions

**What happened.** In the seeded run, 16 questions went through the retry round (extra retrieval, then a new answer
and a new check). Compared with the same run without retry (`eval/answers/qwen3_4b_seed42_noretry/`): 3 improved
to a correct answer (q03 and q33 abstain → accept, q22 abstain → partial), mq02 went from abstain to a wrong
partial answer, 8 stayed abstain, 2 stayed partial, and **2 got worse: mq01 and q41 went from partial to
abstain**. No question that skipped the retry changed. Overall, abstentions fell from 17 to 15.

- mq01 without retry: "Q1 FY2027 revenue growth was 19%. FY2026 revenue growth was 18%". Both match the gold
  answer (18.8% and 17.8%, rounded). With retry the new draft mixed up the periods, both claims were rejected, and
  the system abstained.
- q41 without retry: the correct iPhone figures, $85,269M and $54,252M (the wrong "22% drop" claim was removed).
  With retry the model started "Let's analyze the evidence..." and made no supported claim, so it abstained.

**Why.** The retry regenerates the **whole** answer from a larger prompt and keeps only the new one. Supported
claims from the first round are thrown away, so the round can lose what it already had. It was triggered by
"no supported comparison", which a missing calculation causes as well as missing evidence.

**What would fix it.** Keep the supported claims of the first round and merge them with the second round's. Never
let a retry turn a partial answer into an abstention. Trigger retrieval only for a real coverage gap (a company or
period without evidence), not for a missing comparison claim.

---

## 8. Question-type classifier: the fine-tuned transformers lost to TF-IDF

**What happened.** On validation the fine-tuned encoders were clearly best (macro-F1: bge-small 0.908 ± 0.018,
DistilBERT 0.868 ± 0.011, TF-IDF 0.767). On the 25 test questions they were clearly worst (macro-F1: TF-IDF 0.797,
DistilBERT 0.550 ± 0.048, bge-small 0.547 ± 0.039). The encoders called most temporal test questions multi_hop (0–1 of
4 right; TF-IDF 4 of 4) (`docs/results_summary.md` EXP-007).

**Why.** Distribution shift. The 420 training questions and the validation split were drafted by AI in one uniform
style; the test questions were written differently. The encoders learned the style as well as the meaning, and the
validation set came from the same style, so it could not show the problem. TF-IDF uses keywords ("compare", "latest",
a year) that do not depend on style. The gap is far larger than the variation over three seeds, so it is not a bad
run.

**What would fix it.** Train on, or at least validate on, human-written questions in the style of real users; add
paraphrases of each type. Until then the router uses TF-IDF (a post-hoc decision, stated as such).

---

## 9. Retrieval failures beyond multi-step

- **The router's set-1 advantage was partly in-sample.** Strict Recall@10 0.667 on set 1 (rules written while reading
  it) vs 0.542 on set 2 (written after the freeze), where it only equals dense retrieval (`results_summary.md`
  EXP-006). Why: rules fit the questions they were written for. Fix: tune routing on a separate development set.
- **Three router bugs, found on set 2 and still present in the frozen router used by the app.** q26 "latest 10-K" got
  the latest-10-Q filter; q38 "which companies" removed the named company (NVIDIA); q41 product names ("iPhone") are not
  mapped to a company. They are fixed only in `router_version: fixed` (post-hoc), which changes no score (EXP-008).
- **Equal-weight RRF lets BM25's wrong hits push dense's correct ones out** (q08, q15, q22; `docs/decisions.md` D13).
  Fix: weights per question type, learned on a development set.
- **The facts lookup lowers some ranks.** q03 drops from rank 1 to 9; q16, q22 and q43 lose rank, mq02 loses its
  lenient piece (EXP-008). For "restructuring" it takes Intel's `RestructuringCharges` (3,969) instead of the note
  total (4,294). Why: the facts chunks get weight 2 and push text evidence down; the alias table maps a metric to the
  first matching concept. Fix: add facts as extra evidence instead of competing for the same top-k slots.
- **Extraction limits that hurt retrieval and citations.** Intel's filings have no Item headings in the body (95% of
  its 10-K chunks and 91% of its 10-Q chunks have no section); 743 of 1,484 table-heavy chunks start mid-table
  (headers in the previous chunk); 56 of 7,715 chunks exceed bge's 512-token limit (`results_summary.md` §1).
- **Query stop-word removal can drop a useful word** (q01 rank 3 → 6; D11).

---

## 10. Document processing

- **Document classifier.** Leave-one-company-out document accuracy 0.737, chunk accuracy 0.490. Most errors are
  10-Q → 10-K (7) and 10-K ↔ annual report; "other" is never predicted (`results_summary.md` §5). Why: these forms
  contain the same financial statements and vocabulary. The stored `doc_class` of the corpus documents comes from a
  model trained on those same documents, so it is optimistic; only uploads get a truly unseen prediction. Fix:
  structural features (cover page, "FORM 10-Q", period length) besides vocabulary.
- **MinHash on lightly edited copies.** Planted copies with 5% of words changed: LSH made 49/50 candidates, but 0/50
  passed the 0.8 threshold, because 5-word shingles turn a 5% edit into Jaccard ≈ 0.63 (`results_summary.md` §4).
  The threshold and the edit level do not match. Borderline pair: MSFT 10-Qs Dec 2025 vs Mar 2026 (estimate 0.82,
  exact 0.79). Fix: shorter shingles or a lower threshold for chunks, chosen on a development set.

---

## 11. Generation

- **The model ignores explicit instructions about periods.** On a development question it called NVIDIA's quarter
  (ended 25 Oct 2026, Q3 fiscal 2027) "Q3 2026", even after a prompt rule said to use only the period names shown in
  the evidence. The verifier rejected the claim for its period (`docs/ai_usage_log.md`, answer generation and
  verifier rows). A prompt cannot guarantee correctness; this is the reason for an independent verifier.
- **Temperature 0 was not deterministic.** Before the seed was fixed, 11 of 37 questions that never retried gave
  different answers between runs with identical evidence (`results_summary.md` §9). Fix: a fixed seed (identical runs
  on Ollama 0.40.21) and a pinned server version (section 6).

---

## 12. App robustness (found in testing and in the code audit; all fixed)

| problem | how it was found | effect if not fixed | fix |
|---|---|---|---|
| upload form used a session key that Streamlit reserves | live upload test | every upload showed an error after the document was already stored | form key renamed |
| warm-up loaded the model without `num_ctx` | `ollama ps` showed context 4096 | the first real question reloaded the model | warm-up sends the generation options |
| Ollama used ~12.5 GB RAM (parallel slots) | out-of-memory crash of a run | app could crash in the demo | D34 settings: 3.9 GB, 100% GPU |
| free-text "period" on upload was not validated | code audit | one typo broke every later answer citing that document | ISO date check |
| uploaded XBRL facts stayed in memory after "remove" | code audit | answers could cite removed numbers while the app said the corpus was restored | facts reload on refresh |
| an impossible date ("February 30") crashed Ask and Compare | code audit | crash on a typo | invalid dates treated as no period |
| the upload flag was set in a second transaction | code audit | a failed upload could leave a document in the evaluation corpus | one transaction |
| scripts could overwrite the frozen answer folder | code audit | the labelled verifier claims would lose their source | scripts stop if the folder has answers |

After the audit fixes, retrieval and contradiction outputs were identical to the saved results (`docs/decisions.md`
D38).

---

## 13. Evaluation-process issues

These are failures of the evaluation process, not of the system; each was found and corrected or reported.

- **Ground truth drafted by AI, checked by one person.** All 50 questions and reference answers were drafted by AI and
  verified once by the author; no second checker (`eval/README.md`). A draft gold answer (q01) contained details not in
  its evidence quote and was corrected (`docs/ai_usage_log.md`).
- **Unverified relevance judgments.** 89 of 225 were not verified; scores are reported as bounds (D36).
- **A label definition was too broad.** "Terminology" first included different metrics; after evaluation it was
  narrowed and c26 changed to none. Both scores are reported (v1 0.913 → 0.935).
- **A hand edit corrupted a data column.** c45 and c46 were marked synthetic by a manual CSV edit; found in a repo
  check, fixed, results unchanged.
- **Documentation described a process that did not happen.** The evaluation README first described questions "written
  by me" and a second check; it was corrected to the real process.
- **Early retrieval numbers are not reproducible.** EXP-001 to EXP-004 were measured before the relevance judgments
  existed; only later, reproducible numbers are reported as results.
- **The automatic answer score has blind spots.** It counts every number in the reference answer, including context
  values the question did not ask for, and it misses rounded numbers (agreement with human labels 24/33, reliable only
  at 0 and 1).
- **The dependency criterion counts claims.** Duplicated text looks like dependency and a damaged comparison can look
  like survival (`eval/dependency_test.md`).
- **The verifier sample is stratified by verdict.** Real-claim rates describe the sample, not how often each verdict
  occurs.