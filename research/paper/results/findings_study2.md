# Study 2: Diagnostic support results (20 real clinical cases)

## Case sources

20 cases from real, open-access publications in PMC/Europe PMC, each cited individually by DOI/PMCID in `datasets/clinical_cases.py`. Coverage: 4 SLE, 5 APS, 3 Sjögren, 1 RA + 1 distractor (paraneoplastic arthritis with RA-positive serology), 3 MCTD, 3 Rhupus. The laboratory findings sent to `ai-diagnostic` are exactly those reported in each article (no value was invented), and `clinical_diagnosis` (presenting complaint) never contains the final diagnosis.

## Final result (configuration deployed: RAG disabled)

Initial run without RAG (`without_rag/`, used as the reference before the RAG investigation started):

| Metric | Value |
|---|---|
| Top-1 accuracy | 90% (18/20) |
| Top-3 accuracy | 95% (19/20) |

Final confirmation run, same configuration, performed after RAG was disabled (`final_state_rag_disabled/`); see finding 6b below:

| Metric | Value |
|---|---|
| Top-1 accuracy | 85% (17/20) |
| Top-3 accuracy | 90% (18/20) |

`case_14` (distractor, paraneoplastic arthritis) fails in all 4 runs without exception; see the dedicated section below. `case_11` (Sjögren with renal tubular acidosis and severe hypokalemia) always fails top-1, but its top-3 status varies between runs of the same configuration (see finding 6b): the model never ranks Sjögren as the root cause despite clearly positive anti-SSA/SSB, because the dramatic metabolic picture dominates its reasoning. This is a limitation of the model, not of RAG.

## Timeline of the RAG investigation, including a self-correction

This is documented in detail because the process of reaching the final result is itself the most relevant finding of the study.

**1. First run (with RAG, store holding 1 irrelevant case).** Top-1 85% vs. 90% without RAG. `clinical-rag` held a single stored case (a 69-year-old man with metabolic syndrome), injected into every query regardless of relevance (similarity 0.375), with a note ("thrombocytopenia without autoimmune etiology") that misled the model on `case_12` (it answered APS instead of Sjögren).

**2. First fix: minimum similarity threshold (0.6).** `CLINICAL_RAG_MIN_SIMILARITY` was added to `ai-diagnostic` to discard weak matches. On re-run, `case_12` got the correct diagnosis (Sjögren) and the RAG result matched the no-RAG result (90%/95%). **At the time this was interpreted as a successful fix.**

**3. Attempt to populate the store with 6 new real cases** (systemic sclerosis, ANCA vasculitis, antisynthetase syndrome: categories different from the 20 test cases, so as not to contaminate the benchmark). On re-run: **15 of 20 cases changed their top-1**, several to plainly wrong answers (e.g., `case_02`, a confirmed SLE, gave "antisynthetase syndrome" as top-1).

**4. Root-cause diagnosis: no reliable separation between genuine and false matches.** `clinical-rag` was queried directly with profiles nearly identical to the seeded cases:

| Query | Similarity | Correct case retrieved? |
|---|---|---|
| Profile ≈ identical to the seeded antisynthetase syndrome case | **0.844** | Yes |
| Same antisynthetase syndrome case, queried with the unrelated SLE profile of `case_02` | 0.746 | n/a (false positive) |
| Profile ≈ identical to the seeded ANCA vasculitis case | **0.749** | Yes, but tied with the false-positive range |
| Profile ≈ identical to the seeded systemic sclerosis case | **0.685** | **No**: it retrieved the wrong case (antisynthetase syndrome) |

A genuine match can score a *lower* similarity (0.685) than a spurious one (0.746). With this embedding (a generic multilingual sentence-transformer over concatenated age/sex/analyte text) and this store size, no threshold cleanly separates right from wrong. Raising the number does not fix a lack of signal.

**5. Decision: disable RAG** (`clinicalRagEnabled: false` in the chart). The 20 cases were re-run with RAG disabled to confirm the final state.

**6. Important self-correction:** with RAG disabled, `case_12` **failed again** (APS instead of Sjögren, although Sjögren stays in the top-3). This shows that the "fix" observed in step 2 was **a coincidence of the model's sampling** (`temperature=0.1`, not deterministic), not a causal effect of the RAG threshold: with the same effective context (no useful RAG information), the model gives different answers in different runs for this borderline case. The original interpretation is corrected here rather than left as it was. It is a real example of why a single run is not enough to attribute causality in a system with stochastic sampling.

**6b. Second finding, discovered in a later content review (2026-10-05):** in that same final run (RAG disabled), `case_11` **also changed** relative to the original `without_rag/` run: Sjögren disappears entirely from its top-3 (it was second before; now the list holds only 2 diagnoses and neither is Sjögren). The aggregate result of the final confirmation run (RAG disabled) is therefore **top-1 85% (17/20), top-3 90% (18/20)**, NOT equal to the original 90%/95% baseline as had first been assumed (the "final state" figure had initially been copied from the baseline without rescoring the actual run). Corrected in `score_diagnostic.py` (columns `top1_final_disabled`/`top3_final_disabled`, which regenerate `results/summary_diagnostic.json`). The finding strengthens the methodological argument rather than weakening it: even the no-RAG configuration, run twice identically, is not perfectly reproducible.

## Secondary finding: the system does not consider malignancy in the differential

The distractor case (`case_14`, paraneoplastic arthritis from gastric adenocarcinoma with false-positive RF and anti-CCP) **failed in all 4 runs**: top-1 was always "rheumatoid arthritis", despite explicit oncological red flags (12 kg weight loss, microcytic anemia, CRP 17.3 mg/dL, ESR 94 mm/h). The system consistently anchors on the diagnosis suggested by the positive serology without generating alternatives that consider an underlying neoplastic process, with or without RAG.

## Compound and overlap diagnoses

In the 3 Rhupus cases (RA + SLE) and the SLE case with secondary APS, the system never used the overlap-syndrome term, but it consistently listed both real components of the diagnosis in the top-2.

## Conclusion on RAG

`clinical-rag` as implemented (generic text embedding of concatenated fields + ChromaDB, with no weighting for matching LOINC codes or specific analytes) **showed no benefit in any configuration tested**, and with a minimally populated store it was shown to **actively degrade** the differential. The cause is not the lack of data by itself, but that the similarity method does not carry enough signal to discriminate real clinical relevance in embeddings of short, structured text. Rethinking the retrieval mechanism (e.g., weighting by overlap of LOINC codes or specific serology patterns, not only semantic text similarity) is a prerequisite before populating the store again, rather than just adding more cases.

## Limitations of this study

- N=20, pilot: not enough for statistical significance
- Top-1/top-3 scoring by a single evaluator who is not a licensed clinician, with synonym equivalence documented case by case in `score_diagnostic.py`
- The language model (`vllm-reasoning`, temperature=0.1) is not deterministic. It was observed directly in `case_12` that the same effective context can give different answers between runs; the reported top-1/top-3 results come from a single run per condition, not an average of several runs
- The RAG toggle is service-wide, not per request, so the runs were done sequentially, not interleaved
- Raw outputs of the intermediate RAG configurations (steps 1 to 3) were not preserved in this repository; the committed request/response records cover the initial no-RAG run and the final RAG-disabled run
