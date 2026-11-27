# Study 1: Extraction results (150 synthetic reports)

## Baseline: overall metrics

| Metric | Value |
|---|---|
| Analyte detection recall | 95.8% (1,992 expected analytes) |
| Name precision (among detected) | 89.1% |
| Value accuracy (among detected) | 92.0% |
| Reference-range accuracy | 92.6% |
| Overall F1 (analyte, value) | 92.9% |
| Spurious observations per report (hallucinations) | 0.21 on average |

## Baseline: per template (recall / value / range / F1)

| Template | Recall | Value | Range | F1 |
|---|---|---|---|---|
| 1 Simple | .96 | .98 | 1.00 | .95 |
| 2 Letterhead | .94 | .96 | .97 | .94 |
| 3 Panel grid | .97 | **.82** | **.82** | .89 |
| 4 Abbreviated | .97 | **.74** | **.79** | .84 |
| 5 Scanned | .98 | .94 | .85 | .96 |
| 6 Bilingual | .97 | .94 | .96 | .95 |
| 7 Stamped | .95 | .99 | .99 | .95 |
| 8 Narrative | .92 | .87 | .90 | .89 |
| 9 Portal | .93 | .98 | .99 | .94 |
| 10 Multi-page | .98 | .97 | .98 | .97 |

**Template 4 (abbreviated)** is the weakest. Non-standard nomenclature and concatenated units degrade extraction more than any other factor tested, image quality included.

## Baseline: patient and report metadata

| Field | Accuracy |
|---|---|
| Patient name | 100% |
| Report date | 92.0% |
| Accession number | 38.7% (see qualitative finding) |
| Sex captured correctly | see bug below |
| **Bug: sex/age smeared into `date_of_birth`** | 8.7% of reports |

## Qualitative findings (with evidence)

### 1. Systematic font-induced digit substitution: template 3 (dense grid)

The accession number `NHI-2026-XXXXX` is consistently transcribed as `NHI-2826-XXXXX` in EVERY report of this template (monospaced, small font). A 0→8 confusion induced by the font rendering, not random noise.

```
GT:  NHI-2026-55718   ->   extracted: Folio NHI-2826-55718
GT:  NHI-2026-27589   ->   extracted: Folio NHI-2826-27589
```

### 2. Letter confusion under image degradation: template 5 (scanned)

`NHI` is consistently read as `NMI` under simulated rotation and noise, plus random single-digit errors (unlike the systematic error of template 3).

```
GT:  NHI-2026-39272   ->   extracted: Folio NMI-2026-39272
GT:  NHI-2026-36137   ->   extracted: NMI-2606-36187
```

One case (`labtest_067`) confused the whole accession number with a patient ID from another field: a field-assignment failure, not only a digit error.

### 3. Qualitative serology: titer misread as magnitude

A positive ANA with a titer (`Positivo 1:320 patrón moteado`) was extracted as `value: 1640000, value_type: "numeric"`, losing the titer format. The pipeline also assigns no LOINC code to any qualitative serology (`loinc_code: null` in 100% of observed cases), unlike quantitative analytes, which receive one consistently.

### 4. Inconsistent encoding of positive vs. negative results

- Negative → forced to `value: 0, value_type: "numeric"`
- Positive (e.g., anticardiolipin) → sometimes `value: "24 GPL-U/mL", value_type: "text"` (number and unit concatenated into one string instead of being separated)

### 5. Date-of-birth field misused

In templates with a compact age/sex format (e.g., "34/F" in a single cell), the model sometimes puts that raw text into `patient.date_of_birth` (e.g., `"41/F"`) and leaves `patient.sex` as `null`: two distinct fields smeared into one. This happens in 8.7% of the 150 reports.

## First intervention: fixes applied and re-measurement

Based on the findings above, three fixes were applied to the production code (`document-reader`) and the full benchmark was run again on the same 150-report corpus:

1. **Extended LOINC catalog:** the 8 autoimmune serology analytes were added (previously missing from `terminology.py`, the root cause of `loinc_code: null`).
2. **Variation-tolerant name matching:** `find_definition` now has a similarity fallback (difflib, threshold 0.85) for typos and truncated names, instead of requiring an exact or prefix match. This benefits the 76 pre-existing definitions, not only the new ones.
3. **Image resolution:** `RENDER_DPI` 96→150 and `MAX_IMAGE_DIMENSION` (the real bottleneck, not the DPI) 1024→1600.

| Metric | Before | After |
|---|---|---|
| Detection recall | 95.8% | 96.6% |
| Name precision | 89.1% | **92.2%** |
| Value accuracy | 92.0% | 92.5% |
| Range accuracy | 92.6% | 93.1% |
| Overall F1 | 92.9% | **94.0%** |
| Spurious observations (hallucinations) per report | 0.207 | **0.100** |
| Accession number with the systematic digit correct | 38.7% | 38.7% (unchanged) |

**Negative result, and a valid finding:** the systematic 0→8 (template 3) and H→M (template 5) substitutions persist **identical, character for character**, after the image resolution increase. This rules out the hypothesis that it was an image quality or resolution problem and points to a perceptual bias of the 8B vision model with that specific monospaced-font/rotation combination, which image preprocessing alone cannot fix.

**Attribution limitation:** fixes 1–2 and fix 3 were deployed together before re-measuring, so the improvement in F1 and spurious observations cannot be attributed cleanly to a single one of them. Because the accession-number bug (the only measurement that specifically isolated the resolution hypothesis) did not change, it is reasonable to attribute the observed improvement mainly to fixes 1–2 (LOINC and matching) rather than fix 3 (image resolution).

## Second intervention: vision-model swap plus deterministic extraction

The question was whether a different vision model would further reduce hallucinations. Hardware context: the GPU (RTX 3090, 24 GB) had already failed with an earlier attempt to run Qwen3-VL-32B-Instruct-AWQ-4bit (recorded in the platform's development history: the weights alone take 20.83 GB, leaving under 3 GB for the KV cache, which ends in an out-of-memory error). Qwen-VL has no intermediate size between 7B/8B and 32B, so "bigger, same family" is not a viable option on this hardware.

Instead, **RolmOCR** (Reducto AI) was tested: a fine-tune of Qwen2.5-VL-7B specialized in OCR (olmOCR-mix dataset, 15% rotated data), with the same size and VRAM cost as the original model and no out-of-memory risk.

| Metric | Baseline | +LOINC/matching/DPI | +RolmOCR | +RolmOCR +deterministic regex |
|---|---|---|---|---|
| Laboratory value F1 | 92.9% | 94.0% | 95.8% | **95.9%** |
| Report date correct | 92.0% | 92.0% | 59.3% | **95.3%** |
| Accession number correct | 38.7% | 38.7% | 18.0% | **98.0%** |
| Age/sex bug in `date_of_birth` | 8.7% | 8.7% | 2.7% | 2.7% |
| Hallucinations per report | 0.207 | 0.100 | 0.080 | 0.080 |

**Intermediate finding (a real trade-off):** RolmOCR improved the reading of clinical values but **noticeably worsened** the report date and the accession number. It systematically confused the sample-collection date with the report date when both appeared together (e.g., "Toma 2026-07-01 / Rep 2026-07-02" → extracted 2026-07-01), reproducibly across 3 independent templates. An explicit prompt change to disambiguate the two dates **had no effect at all**: evidence that the OCR fine-tune traded away instruction-following flexibility outside its training distribution, which prompt engineering cannot fix.

**Final fix:** instead of asking the model to tell the fields apart, a deterministic regex extraction over the PDF's embedded text was added (`extract_deterministic_report_fields`). It overrides the model's answer when the document is not a scan (`profile.requires_ocr == False`) and the match is unambiguous. Because born-digital PDFs have a lossless text layer, this does not depend on the model's OCR quality at all. Result: the accession number went from 38.7% (the best earlier case) to 98.0%, and the date from 59.3% to 95.3%, without giving up RolmOCR's improvement on clinical values.

**Final configuration deployed:** RolmOCR + extended LOINC catalog + fuzzy name matching + higher image resolution + deterministic date/accession extraction. All five were run together in the final benchmark; isolating the exact contribution of the image resolution change (which showed no measurable effect by itself in the first experiment) remains a declared limitation.

## Implications

The system is reliable for standard quantitative panels (F1 above 0.94 in 6 of 10 formats at baseline) but has reproducible, format-specific failure modes, not random ones. A real deployment should mitigate them with field validation (e.g., an accession-number checksum, mandatory LOINC codes for serology, forced separation of age and sex).
