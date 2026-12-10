# ADR-001 Domain and corpus

**Status:** accepted 2026-12-10 (user decision)

**Problem.** The brief requires a legally usable, heterogeneous corpus that supports entity/relation
extraction, multi-document questions and contradiction detection, with answers we can verify ourselves.

**Options.** Financial (SEC EDGAR), healthcare (ClinicalTrials.gov + PMC OA), scientific literature,
legal, news, sustainability, recruitment, supply chain.

**Decision.** Financial intelligence on SEC EDGAR filings of Apple, Microsoft, NVIDIA, Intel, AMD.

**Reasons.**
- Free, documented, lawful access (public filings, JSON APIs without keys).
- XBRL gives auditor-tagged numbers: an independent ground truth for reference answers and for the verifier.
- Natural period / scope / terminology confounds (different fiscal years, segments, GAAP vs non-GAAP).
- Healthcare rejected as primary: verifying clinical answers needs domain expertise; recruitment rejected: personal data.

**Expected limitations.** Few genuine contradictions in audited filings; long, table-heavy documents.

**Evaluation.** Corpus inspection report (`scripts/inspect_store.py`): counts per format, restatement candidates,
and whether each query type in the evaluation set has supporting documents.
