# The 7-Level Interaction Cascade — Detailed Reference & Literature

Every interaction (drug–drug, substance–drug, substance–substance) is evaluated through up
to seven independent evidence levels. **Severity** = the worst severity any level returns;
**confidence** scales with the *number* of levels that fire (multi-level corroboration).
Implementation: `PRISM/src/cascade.py` (offline-capable) + `live_apis.py` (L2/normalization).

Severity ranking: `life_threatening > major > moderate > minor`.
Confidence: 1 level → low · 2 → moderate · 3 → high · ≥4 → very_high.

For each level below: **what it captures · how PRISM computes it · key literature ·
expert/NSF-grade upgrade path.**

---

## Level 1 — Curated DDI knowledge bases (DDInter + DrugBank) + substance KB
**Captures.** Expert-curated drug–drug and (PRISM's addition) **substance–substance**
interactions. This is where the **Case-14 fix** lives: opioid+benzodiazepine,
opioid+alcohol (FDA black box), cocaine+alcohol (cocaethylene), "speedball," etc.
**Computes.** `SUBSTANCE_SUBSTANCE_KB` keyed by proxy pharmacologic class (heroin→opioid,
street benzos→benzodiazepine), matched via `classes_of()`. Drug–drug curated facts come
from the `known_interactions` table.
**Literature.**
- Xiong G, et al. *DDInter: an online drug–drug interaction database.* Nucleic Acids Res. 2022;50(D1):D1200–D1207.
- Wishart DS, et al. *DrugBank 5.0.* Nucleic Acids Res. 2018;46(D1):D1074–D1082.
- FDA Drug Safety Communication (2016): boxed warning, opioid + benzodiazepine.
- Jones CM, McAninch JK. *Emergency department visits and overdose deaths from combined use of opioids and benzodiazepines.* Am J Prev Med. 2015.
**Upgrade path (NSF).** License/ingest the full DDInter + DrugBank DDI tables (currently a
curated seed); add structured severity provenance; expand the substance KB to a formally
reviewed ontology with inter-rater reliability (κ) reported.

## Level 2 — FDA structured product labeling (OpenFDA) — *live*
**Captures.** What the manufacturer's FDA label actually says: `drug_interactions`,
`warnings`, `boxed_warning`, `contraindications`, `clinical_pharmacology`.
**Computes.** `live_apis.openfda_label_interaction()` queries `api.fda.gov/drug/label.json`
and scans those sections for a mention of the partner agent; boxed/contraindication → major.
Verified live (buprenorphine↔benzodiazepine, warfarin↔fluconazole).
**Literature.**
- Kass-Hout TA, et al. *OpenFDA: an innovative platform providing access to a wealth of FDA's publicly available data.* J Am Med Inform Assoc. 2016;23(3):596–600.
- FDA Structured Product Labeling (SPL) standard (HL7).
**Upgrade path.** Replace substring scan with section-aware NLP (negation handling,
class-vs-member resolution so a label citing "benzodiazepines" matches *alprazolam*);
cache labels locally for reproducibility and offline NSF demos.

## Level 3 — CYP450 enzyme interactions
**Captures.** Pharmacokinetic interactions: a strong inhibitor/inducer of the CYP isozyme
that metabolizes the partner drug (e.g., bupropion/paroxetine = CYP2D6 inhibitors →
↑ exposure of 2D6 substrates).
**Computes.** `CYP` dict of inhibitors/inducers/substrates for 1A2, 2B6, 2C8, 2C9, 2C19,
2D6, 3A4; `_cyp_interaction()` flags inhibitor↔substrate pairs.
**Literature.**
- Flockhart DA. *Drug Interactions: Cytochrome P450 Drug Interaction Table.* Indiana University (the "Flockhart Table"); updated Hisaka A, et al.
- FDA. *Drug Development and Drug Interactions: Table of Substrates, Inhibitors and Inducers* (2023).
- Hachad H, et al. *DIDB / quantitative prediction of CYP-mediated DDIs.*
**Upgrade path.** Add fractional metabolism (fm) and inhibitor Ki to move from binary flags
to **quantitative AUC-ratio prediction** (static mechanistic model, Fahmi/FDA); add
UGT and induction kinetics.

## Level 4 — Pharmacodynamic overlap (additive-effect "stacks")
**Captures.** Same-direction effects that sum even without a PK interaction: CNS/respiratory
depression, serotonergic, QTc prolongation, anticholinergic, seizure-threshold,
hepatotoxic burden.
**Computes.** `PD_PROPERTY` maps classes→properties; shared properties between two agents
trigger a stack (CNS-depression or serotonergic → major). Drives the **triple CNS-depressant**
compound alert.
**Literature.**
- Boyer EW, Shannon M. *The serotonin syndrome.* N Engl J Med. 2005;352(11):1112–1120.
- Dunkley EJ, et al. *Hunter Serotonin Toxicity Criteria.* QJM. 2003.
- Dasgupta N, et al. *Cohort study of the impact of high-dose opioid analgesics and benzodiazepines.* Pain Med. 2016. / Sun EC, et al. BMJ. 2017 (opioid+benzo respiratory depression).
- Tisdale JE. *Drug-induced QT interval prolongation.* (risk-score model); Woosley RL, CredibleMeds QTdrugs list.
- Salahudeen MS, et al. *Anticholinergic burden quantified by anticholinergic risk scales.* BMC Geriatr. 2015.
**Upgrade path.** Replace boolean stacks with **weighted burden scores** (e.g.,
anticholinergic cognitive burden, validated QTc risk score, MME for opioids) so severity is
dose- and count-graded, not just present/absent.

## Level 5 — Pharmacological class combinations
**Captures.** Named high-risk class pairings independent of specific members: MAOI +
serotonergic, beta-blocker + stimulant, opioid + benzodiazepine (FDA black box).
**Computes.** `_class_combo()` matches class sets to a small rule table with explicit
mechanism text.
**Literature.**
- FDA boxed warning (2016): opioids + benzodiazepines.
- Gillman PK. *Monoamine oxidase inhibitors, opioid analgesics and serotonin toxicity.* Br J Anaesth. 2005.
- Richards JR, et al. *Beta-blockers, cocaine, and the unopposed alpha-stimulation debate.* J Emerg Med. 2017.
**Upgrade path.** Encode as a small ruleset with citations + override logic (e.g.,
cardioselective β-blocker nuance), and expose the rule provenance in the UI.

## Level 6 — FAERS disproportionality signals (PRISM's own DB) — *Phase 2*
**Captures.** Real-world post-market evidence: is the (drug, adverse-event) pair reported
*disproportionately*? PRISM stratifies by **substance co-mention** (the novel analysis).
**Computes.** Phase-2 pipeline mines 7.47M de-duplicated FAERS cases → ROR, PRR, IC (BCPNN),
EBGM (EB05) → `faers_signals` table → `_faers_lookup()` (cascade L6) + tools
`query_faers_signals`, `run_disproportionality`.
**Literature.**
- Evans SJW, Waller PC, Davis S. *Use of proportional reporting ratios (PRRs) for signal generation.* Pharmacoepidemiol Drug Saf. 2001;10:483–486.
- Rothman KJ, Lanes S, Sacks ST. *The reporting odds ratio and its advantages over the PRR.* Pharmacoepidemiol Drug Saf. 2004;13:519–523.
- Bate A, et al. *A Bayesian neural network method for adverse drug reaction signal generation (BCPNN / IC).* Eur J Clin Pharmacol. 1998;54:315–321.
- DuMouchel W. *Bayesian data mining in large frequency tables (EBGM/MGPS).* Am Stat. 1999;53:177–190. / Szarfman A, et al. Drug Saf. 2002.
**Upgrade path.** Add formal **MGPS** (full empirical-Bayes, not the method-of-moments
approximation), subgroup/stratified disproportionality with interaction tests, and signal
validation against curated references (precision/recall vs. SIDER/labels).

## Level 7 — DrugBank DDI + transporter interactions
**Captures.** Transporter-mediated PK interactions (P-gp/ABCB1, OATP/SLCO1B1, OCT/SLC22)
and DrugBank's broader DDI graph. Currently supplemented via the curated
`known_interactions` table.
**Literature.**
- Giacomini KM, et al. (International Transporter Consortium). *Membrane transporters in drug development.* Nat Rev Drug Discov. 2010;9:215–236.
- König J, Müller F, Fromm MF. *Transporters and drug–drug interactions.* Pharmacol Rev. 2013;65:944–966.
**Upgrade path.** Ingest DrugBank transporter substrate/inhibitor annotations; flag
OATP1B1 (statin myopathy), P-gp (digoxin), and renal OCT2/MATE pairs explicitly.

---

## Compound-risk synthesis (post-cascade)
After the three checks, `compound_risk()` scans for emergent patterns the pairwise checks
miss: **triple CNS-depressant stack**, **naloxone candidacy**, **opioid polysubstance stack**,
**cocaethylene risk**, **Beers-criteria** (age ≥65), **gabapentinoid abuse potential in SUD**,
**teratogenicity** (pregnancy + valproate/carbamazepine/lithium).
**Literature.** AGS Beers Criteria 2023 (J Am Geriatr Soc); Pennings EJM, et al.
*Effects of concurrent use of alcohol and cocaine* (cocaethylene). Addiction. 2002;
Tomson T, et al. *Valproate teratogenicity.* Lancet Neurol. 2018.

## Auto-screening triggers
`add_substance` auto-queues validated instruments: AUDIT (Saunders JB, et al. Addiction
1993), CUDIT-R (Adamson SJ, et al. 2010), DAST-10 (Skinner HA. Addict Behav. 1982),
GAD-7 (Spitzer RL, et al. Arch Intern Med. 2006), PHQ-9 (Kroenke K, et al. J Gen Intern
Med. 2001), Beers (AGS 2023), MoCA (Nasreddine ZS, et al. J Am Geriatr Soc. 2005).
