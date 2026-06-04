# PHASE 2 — FAERS Pharmacovigilance
*The real-world evidence: has a drug–substance–event combination actually been reported to
harm people, disproportionately?*

**Code root:** `FAERS/pipeline/`  ·  **Module:** `substance_detection.py`  ·
**Outputs:** `FAERS/pipeline/results/`  ·  **Methods memo:** `FAERS/pipeline/METHODS.md`

---

## 1. Aim
Mine the FDA Adverse Event Reporting System (FAERS, 2020Q1–2024Q4) for disproportionality
signals linking SUD-relevant medications, illicit/emerging substances, and adverse events —
and quantify how co-reported substance use *modifies* a drug's signal.

## 2. Data-reality finding (proposal rigor point)
Public FAERS ASCII contains **only structured coded tables** (DEMO, DRUG, REAC, OUTC, INDI,
THER, RPSR) — **no free-text narratives.** The build spec's narrative/NER steps don't apply;
substance detection therefore runs over structured fields (drugname, prod_ai, indi_pt,
reaction PT), the standard approach for FAERS substance-co-use studies. *(scispaCy NER and a
licensed MedDRA SOC dictionary are documented as additive, not blocking.)*

## 3. Pipeline (paths)
`01_parse_faers.py` parse + de-duplicate → `03_filter_sud.py` SUD-med filter + normalization
+ substance flags → `05_disproportionality.py` triples + 4-method DA + substance-stratified +
temporal → `06_export_manuscript.py` validation + tables + figures. Detector:
`substance_detection.py` (primary / contextual / exclusion regex per substance).

## 4. Scale & methods
- 8.74M report-versions → **7.47M unique cases** (14.4% duplicate versions removed; keep
  latest caseversion per caseid).
- **819,964 SUD-medication cases**; **58,646 substance-mention cases**.
- 100,650 drug–event combinations (n≥3) → **47,103 ROR signals**.
- Four disproportionality measures per (drug, event): **ROR** (+95% CI), **PRR** (+χ²),
  **IC** (BCPNN shrinkage, IC025), **EBGM** (empirical-Bayes Gamma-Poisson, EB05).
  Signal rule: ROR>2 ∧ ROR_lo>1 ∧ n≥3; cross-method agreement reported; evidence grade A–D.
- **Novel analysis:** substance-stratified ROR (with vs without substance co-mention) +
  z-test on the lnROR difference. Temporal: annual ROR.

## 5. Validation (methodological confidence)
Top signals reproduce **known FDA labeling / black-box AEs** — strong positive controls:
olanzapine→post-injection delirium/sedation (Zyprexa Relprevv), valproate→foetal
anticonvulsant syndrome + congenital malformations, acamprosate→Wernicke-Korsakoff,
disulfiram→alcohol intolerance. The detector passes all exclusion-homonym (alcohol swab,
dronabinol, sodium oxybate, adderall, PCP-visit) and positive-control tests.

## 6. Deployable artifacts → Phase 3
`results/faers_drug_substance_signals.csv` (ROR/PRR/IC/EBGM/CI/n/evidence_level per DEC),
`faers_temporal_trends.csv`, `faers_substance_detection_validation.csv`,
`faers_descriptive_stats.csv`. Imported into `faers_signals` → **cascade Level 6**.

## 7. Key literature
- Evans SJW, Waller PC, Davis S. *PRRs for signal generation.* Pharmacoepidemiol Drug Saf. 2001.
- Rothman KJ, Lanes S, Sacks ST. *The reporting odds ratio.* PDS. 2004.
- Bate A, et al. *Bayesian neural network method (BCPNN/IC).* Eur J Clin Pharmacol. 1998.
- DuMouchel W. *Bayesian data mining in large frequency tables (EBGM/MGPS).* Am Stat. 1999.
- Banda JM, et al. *A curated and standardized adverse drug event resource (reference set).* Sci Data. 2016 (for validation).
- Hauben M, Bate A. *Decision support methods for the detection of adverse events in post-marketing data.* Drug Discov Today. 2009.

## 8. NSF-grade upgrade path
1. **Full MGPS** empirical Bayes (replace method-of-moments EBGM) + **subgroup
   disproportionality** with interaction tests (the substance-modification analysis,
   formalized).
2. **Confounding-by-indication & masking** controls; sensitivity to the "rule of thumb"
   thresholds; calibration against a curated reference set (precision/recall/AUC).
3. **Vigibase / multi-source triangulation** and cross-reference to Phase-1 NSDUH prevalence
   to separate exposure prevalence from true risk.
4. **Causal pharmacovigilance**: self-controlled case series / sequence-symmetry on linked
   claims to move beyond spontaneous-report disproportionality.
5. Emerging-substance early-warning: pipe novel-substance detections into the
   `novel_substances`/`emerging_interactions` tables with a formal promotion rule.
