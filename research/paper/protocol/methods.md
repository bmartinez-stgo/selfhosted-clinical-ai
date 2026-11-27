# Evaluation protocol

Objective: collect empirical evidence on the accuracy of a self-hosted clinical AI platform for two tasks: laboratory-report extraction and autoimmune differential-diagnosis support.

Ethics: no identifiable real-patient data are used at any stage. The extraction benchmark uses entirely synthetic laboratory reports. The diagnostic benchmark uses published, open-access case reports from PubMed Central, that is, secondary data already de-identified by the original publication. Every source is cited.

---

## Study 1: Laboratory-report extraction accuracy

**Design:** N=150 synthetic laboratory reports across 10 visually distinct templates (15 each), each aimed at a different real-world failure mode:

1. Generic single-column table (small clinical laboratory style): baseline
2. Two columns with corporate letterhead: layout baseline
3. Condensed per-panel layout (large reference laboratory style)
4. Non-standard abbreviations and units (nomenclature stress)
5. Scan/photo appearance with rotation and noise (image-quality stress)
6. Bilingual Spanish/English headers (nomenclature stress)
7. Overlaid stamp and signature (visual noise without altering the data)
8. Results in prose, no table (non-tabular structure stress)
9. Digital portal with a simulated QR code and checkbox-style flags (modern layout)
10. Multi-page report, with the continuation page carrying the accession number but not the patient data (exercises the page merge in `document-reader`)

**Content per report:** 5 to 25 analytes (median about 13, varying with how many panels each case requests, as in practice), each with name, value, unit, reference range and a known LOINC code (ground truth in JSON). Panels covered: complete blood count, blood chemistry, lipid panel, thyroid panel, and the autoimmune serology panel that is the system's focus (ANA, anti-dsDNA, SSA/SSB, rheumatoid factor, anti-CCP, antiphospholipid antibodies).

**Procedure:** each PDF is rendered to images exactly as in production (PyMuPDF) and sent to the real `/labs/parse` endpoint of `document-reader` (`OCR_BACKEND=ai-engine`, the deployed backend). The raw response is recorded.

**Metrics** (per report and aggregated):

- Patient and report metadata accuracy
- Analyte detection recall (detected / expected)
- Analyte name precision (correct / detected)
- Value accuracy (exact match or ±1% numeric tolerance)
- Reference-range accuracy
- Overall F1, treating each expected (analyte, value) pair as a retrieval target
- Qualitative analysis of failure modes per template

---

## Study 2: Diagnostic differential accuracy

**Design:** N=20 real clinical cases published in PubMed Central (open access), with explicitly reported autoimmune serology findings and a final diagnosis confirmed in the text. Targeted search: systemic lupus erythematosus, antiphospholipid syndrome, Sjögren syndrome, rheumatoid arthritis, mixed connective tissue disease.

**Procedure:** the laboratory abnormalities and serology reported in each case are extracted and converted to the `ai-diagnostic` input format. The real pipeline is run under each retrieval configuration (ablation):

- `clinical_rag_enabled=true` (with context from `clinical-rag`)
- `clinical_rag_enabled=false`

The full differential produced by `vllm-reasoning` is recorded.

**Scoring:** manual comparison (single evaluator, a declared limitation) of the differential against the published final diagnosis, with synonym equivalence. Metrics: top-1 accuracy and top-3 accuracy (the correct diagnosis appears among the first three items), with and without retrieval.

**Traceability:** every source case is cited by DOI/PMCID. No case is paraphrased without checking it against the original text.

---

## Limitations

- Small N in both studies (pilot, not a clinical trial)
- Extraction evaluated on synthetic data only, not on real laboratory reports
- Diagnostic scoring by a single evaluator who is not a licensed clinician
- Specific model versions fixed at the time of the study (the vision model was Qwen3-VL-8B-Instruct when this protocol was written and RolmOCR in the final configuration; the reasoning model is Qwen2.5-32B-Instruct-AWQ); results do not generalize to other versions
- The system is not clinically validated or approved for diagnostic use
