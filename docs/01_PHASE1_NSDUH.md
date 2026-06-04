# PHASE 1 — NSDUH Population Risk Model
*The epidemiologic "prior": how risky is a patient's demographic × substance profile,
nationally, and is that risk changing over time?*

**Code root:** `NSDUH/corrected/`  ·  **Engine:** `survey_design.py`  ·
**Outputs:** `NSDUH/corrected/results/`  ·  **Methods memo:** `NSDUH/corrected/METHODS.md`

---

## 1. Aim
Estimate the association between past-year substance use and serious mental-health outcomes
(any mental illness AMI, serious mental illness SMI, major depressive episode MDE) in the
U.S. household population, with correct complex-survey inference, and test whether those
associations changed across 2020–2024. Export a deployable risk model for PRISM.

## 2. Data & the four corrected errors
Pooled NSDUH 2020 + 2021–2024 public-use files (n = 265,334; adults 18+ for MH outcomes
n = 213,993). The prior student analysis made four errors this phase fixes:
| Error | Fix (path) |
|---|---|
| Used HPUSE* (provider *asked about* use) | True use recodes MRJYR/ALCYR/… (`01_data_preparation.py`) |
| `freq_weights` → population-sized N → impossibly narrow CIs | Probability weights + design-based variance (`survey_design.py`) |
| Ignored stratification/clustering | Stratified multistage Taylor linearization (VESTR stratum, VEREP PSU) |
| No pooled-weight adjustment | `POOLWT = single-year weight / 5` |

## 3. Methods
- **Design-based survey GLM** (`survey_design.py`): weighted pseudo-likelihood point
  estimates + sandwich variance `V = D⁻¹ G D⁻¹`, design df = #PSU − #strata = 100.
  *Validated*: design SE 0.022 ≈ R-`survey` cluster-robust 0.022, vs naive `freq_weights`
  0.0004. Rao–Scott adjusted Wald F for joint tests; logit-CI survey proportions.
- **Specifications** (`02_primary_models.py`): bivariate, multivariable, +YEAR factor,
  +YEAR×substance interaction; YEAR as factor and continuous (linear trend).
- **Interaction/forest/heatmap** (`03`), **subgroups** (`04`), **6 sensitivity analyses**
  incl. Bonferroni + Benjamini-Hochberg (`05`), **risk stratification + coefficient export**
  (`06`), **manuscript tables/figures** (`07`).

## 4. The critical measurement finding (must be in the proposal's rigor section)
The **2021 NSDUH redesign (web-mode + DSM-5 SUD items)** is a measurement break, proven
empirically: alcohol-use-disorder prevalence "doubles" 5.4%→10.6% across 2020→2021 — an
instrument artifact, not epidemiology. **Decision:** substance *use* exposures + AMI/SMI/MDE
pool all 5 years; *use-disorder* outcomes are restricted to 2021–2024. Every row carries
`METHOD_ERA`. (SAMHSA explicitly cautions against cross-2021 comparability.)

## 5. Headline results (honest, FDR-controlled)
- Strong adjusted associations: cannabis, methamphetamine, Rx-opioid misuse, hallucinogens
  with AMI/SMI/MDE (OR ≈ 1.5–2.3); alcohol weak after adjustment.
- **Associations are stable, not changing:** 0/21 YEAR×substance interactions survive
  Benjamini-Hochberg; ORs robust to excluding 2020; probit ≡ logit.
- Effect modification: cannabis→AMI stronger in females (OR 2.33 vs 1.87, p<0.0001).
- Highest-risk profile: young adult females in poverty with meth + Rx-opioid co-use
  (~74% predicted AMI).

## 6. Deployable artifacts → Phase 3
`results/nsduh_model_coefficients.json` (intercept + reference-coded β for real-time logistic
scoring), `nsduh_risk_profiles.csv` (ranked demographic×substance profiles),
`nsduh_annual_trends.csv` (design-based annual prevalence + CIs). Imported into `prism_db`
(`nsduh_risk_profiles`, `nsduh_annual_trends`, coefficients→`system_config`).

## 7. Key literature
- Heeringa SG, West BT, Berglund PA. *Applied Survey Data Analysis.* 2017 (Taylor linearization).
- Lumley T. *Analysis of complex survey samples* / R `survey` package. J Stat Softw. 2004.
- Rao JNK, Scott AJ. *On chi-squared tests under complex sampling.* Ann Stat. 1984 (Rao–Scott).
- SAMHSA, Center for Behavioral Health Statistics and Quality. *NSDUH 2021/2022 Methodological
  Resource Books* (redesign & comparability cautions).
- Benjamini Y, Hochberg Y. *Controlling the false discovery rate.* J R Stat Soc B. 1995.

## 8. NSF-grade upgrade path
1. **Replicate-weight variance** (BRR/JK) as a cross-check on linearization; report design
   effects per estimate.
2. **Multiple imputation** sensitivity for item nonresponse (currently no imputation).
3. **Bayesian hierarchical / small-area** estimation to push risk profiles to finer
   demographic cells (county metro × race × age) with shrinkage — directly improves the
   Phase-3 patient prior.
4. **Causal framing**: target trial emulation / E-values for unmeasured confounding rather
   than purely associational ORs.
5. Pre-register the analysis; release code + a reproducible container.
