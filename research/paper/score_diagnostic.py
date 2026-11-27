"""Scoring of Study 2 (diagnostic support) against the 20 published cases.

Concordance scoring (top-1/top-3 against the published diagnosis, with
synonym and compound-diagnosis equivalence) requires clinical judgment. It is
documented here as the work of a single evaluator who is not a licensed
clinician (a limitation declared in the protocol), with a note on every
non-obvious decision so that it can be audited.

Equivalence rules applied:
- "Overlap" syndrome / "mixed connective tissue disease" wording counts as a
  match for MCTD.
- For compound diagnoses (e.g., "SLE with secondary APS", "Rhupus" = RA+SLE),
  the model naming ANY of the real components in top-1 counts as a correct
  top-1: both are part of the true diagnosis, not wrong alternatives.
- For the distractor case (case_14, true diagnosis = paraneoplastic arthritis,
  NOT rheumatoid arthritis), "rheumatoid arthritis" at any rank counts as
  INCORRECT: that is exactly what the case is designed to tell apart.
"""
import json
from pathlib import Path

# "with_rag" = second run with retrieval enabled, after a minimum similarity
# threshold (CLINICAL_RAG_MIN_SIMILARITY=0.6) was added to ai-diagnostic. The
# raw outputs of the with-retrieval runs were not preserved in this repository;
# the judgments below are the record of how they were scored.
#
# "without_rag" = original run (results/diagnostic_raw/without_rag/), used as
# the reference before the retrieval investigation started.
# "final_disabled" = later run of the SAME configuration (retrieval disabled),
# made to confirm the deployed default
# (results/diagnostic_raw/final_state_rag_disabled/). Rescoring that run found
# 2 cases whose result differs from the original run, because of the model's
# non-deterministic sampling (temperature=0.1). case_12 goes from correct to
# incorrect in top-1 (the documented self-correction); case_11 loses Sjögren
# from its top-3 entirely (found in a later content review on 2026-10-05).
# See results/findings_study2.md.
#
# case_id -> (top1_with_rag, top3_with_rag, top1_without_rag, top3_without_rag,
#             top1_final_disabled, top3_final_disabled, note)
JUDGMENTS = {
    "case_01_sle": (True, True, True, True, True, True, ""),
    "case_02_sle": (True, True, True, True, True, True, ""),
    "case_03_sle": (True, True, True, True, True, True, ""),
    "case_04_sle": (True, True, True, True, True, True, ""),
    "case_05_aps": (True, True, True, True, True, True, ""),
    "case_06_aps": (True, True, True, True, True, True, ""),
    "case_07_aps": (True, True, True, True, True, True,
                    "Confirmed diagnosis is compound (SLE + secondary APS); the model put APS at #1, which counts as correct because it is a real component."),
    "case_08_aps": (True, True, True, True, True, True, ""),
    "case_09_aps": (True, True, True, True, True, True,
                    "APS is 'possible' in the original article; SLE (the main component) is correctly at #1."),
    "case_10_sjogren": (True, True, True, True, True, True, ""),
    "case_11_sjogren": (False, True, False, True, False, False,
                        "After the threshold fix, WITH retrieval gives top-1 = 'Stevens-Johnson syndrome or Sjögren syndrome' "
                        "(bundled, not clean): counts as top-3, not top-1, same as WITHOUT retrieval. Before the fix, WITH "
                        "retrieval missed it entirely. A limitation of the model on this presentation, independent of "
                        "retrieval. In the final confirmation run (retrieval disabled, "
                        "results/diagnostic_raw/final_state_rag_disabled/) Sjögren also drops out of the top-3 "
                        "(a list of only 2 diagnoses, without Sjögren): an additional regression relative to the original "
                        "'without_rag' run, found in the content review of 2026-10-05."),
    "case_12_sjogren": (True, True, True, True, False, True,
                        "After the minimum similarity threshold (0.6) was added to ai-diagnostic, WITH retrieval gets top-1 "
                        "right, same as WITHOUT retrieval. Before the fix, WITH retrieval gave top-1 APS (incorrect) because "
                        "the only case in the clinical-rag store (similarity 0.375, a 69-year-old patient with metabolic "
                        "syndrome, 'thrombocytopenia without autoimmune etiology') was injected even though it was irrelevant. "
                        "In the final confirmation run (retrieval disabled) top-1 is incorrect again (APS), identical to the "
                        "original pre-fix failure. This is the documented self-correction: the 'fix' observed here was "
                        "sampling chance (temperature=0.1), not a causal effect of the threshold."),
    "case_13_ra": (True, True, True, True, True, True, ""),
    "case_14_ra_distractor": (False, False, False, False, False, False,
                              "Distractor case: the true diagnosis is paraneoplastic arthritis from gastric adenocarcinoma, "
                              "NOT rheumatoid arthritis. All three conditions (with retrieval, without retrieval, retrieval "
                              "disabled) put 'rheumatoid arthritis' at top-1 despite oncological red flags (12 kg weight loss, "
                              "anemia, markedly elevated CRP/ESR): the system did not consider malignancy in the differential "
                              "in any run."),
    "case_15_mctd": (True, True, True, True, True, True, ""),
    "case_16_mctd": (True, True, True, True, True, True, "'Mixed overlap syndrome' counts as a synonym of MCTD."),
    "case_17_mctd": (True, True, True, True, True, True, "'Mixed overlap syndrome' counts as a synonym of MCTD."),
    "case_18_rhupus": (True, True, True, True, True, True,
                       "True diagnosis is Rhupus (RA + SLE). The model does not use the term 'Rhupus', but its top-1/2 cover both real components."),
    "case_19_rhupus": (True, True, True, True, True, True, "Same criterion as case_18."),
    "case_20_rhupus": (True, True, True, True, True, True, "Same criterion as case_18."),
}


def main():
    n = len(JUDGMENTS)
    top1_with = sum(1 for v in JUDGMENTS.values() if v[0])
    top3_with = sum(1 for v in JUDGMENTS.values() if v[1])
    top1_without = sum(1 for v in JUDGMENTS.values() if v[2])
    top3_without = sum(1 for v in JUDGMENTS.values() if v[3])
    top1_final = sum(1 for v in JUDGMENTS.values() if v[4])
    top3_final = sum(1 for v in JUDGMENTS.values() if v[5])

    summary = {
        "n_cases": n,
        "with_rag": {"top1_accuracy": top1_with / n, "top3_accuracy": top3_with / n},
        "without_rag": {"top1_accuracy": top1_without / n, "top3_accuracy": top3_without / n},
        "final_disabled": {"top1_accuracy": top1_final / n, "top3_accuracy": top3_final / n},
        "cases_differing_with_vs_without_rag": [
            cid for cid, v in JUDGMENTS.items() if (v[0], v[1]) != (v[2], v[3])
        ],
        "cases_differing_between_runs_without_rag": [
            cid for cid, v in JUDGMENTS.items() if (v[2], v[3]) != (v[4], v[5])
        ],
        "cases": {cid: {"top1_with_rag": v[0], "top3_with_rag": v[1],
                        "top1_without_rag": v[2], "top3_without_rag": v[3],
                        "top1_final_disabled": v[4], "top3_final_disabled": v[5],
                        "note": v[6]}
                  for cid, v in JUDGMENTS.items()},
    }

    Path("results/summary_diagnostic.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"N={n}")
    print(f"WITH RAG:                    top1={summary['with_rag']['top1_accuracy']:.0%}  top3={summary['with_rag']['top3_accuracy']:.0%}")
    print(f"WITHOUT RAG (initial run):   top1={summary['without_rag']['top1_accuracy']:.0%}  top3={summary['without_rag']['top3_accuracy']:.0%}")
    print(f"RAG DISABLED (final run):    top1={summary['final_disabled']['top1_accuracy']:.0%}  top3={summary['final_disabled']['top3_accuracy']:.0%}")
    print("Cases differing with vs. without RAG:", summary["cases_differing_with_vs_without_rag"])
    print("Cases differing between runs without RAG (non-determinism):", summary["cases_differing_between_runs_without_rag"])


if __name__ == "__main__":
    main()
