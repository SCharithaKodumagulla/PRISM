# Dual-Use Platform — Patient & Physician Experiences
*One validated evidence core (cascade + DB), two audience-appropriate surfaces.*

The same `cascade.py`/`prism_db` powers both audiences; only the **rendering, language, and
permitted actions** differ. This separation is itself an NSF human-factors contribution:
most CDSS are clinician-only; substance-use risk is uniquely one where patient-facing,
non-stigmatizing, harm-reduction information changes outcomes.

---

## 1. Design principles (shared)
- **Evidence, not advice.** Both surfaces surface *what the evidence says* and *how strong
  it is*; neither prescribes. (Validated: 0/14 scenarios overstep — `validate_scenarios.py`.)
- **Confidence is always visible.** Every finding shows severity + how many cascade levels
  corroborate it + the sources.
- **Non-stigmatizing, harm-reduction framing** for substances (esp. illicit) — language
  matters for engagement and equity.
- **Auditable.** Every assessment is reproducible from `cascade_results`.

## 2. Physician surface (clinician decision support)
**Goal:** fast, dense, defensible. **Audience:** prescriber/pharmacist.
- **Interaction Checker** — the 3 cascade checks with `levels_triggered`, per-source detail,
  confidence; compound-risk alerts; auto-queued validated screenings.
- **Compare medication options** (Case-14 style: propranolol vs gabapentin) — side-by-side
  interaction burden to support substitution decisions.
- **FAERS Explorer / Signal Database** — ROR/PRR/IC/EBGM, label-comparison, novelty class.
- **Population Risk** — where this patient sits vs NSDUH national risk; high-risk profiles.
- **Clinical Report** — one-page evidence summary for the chart (with disclaimer).
- **Actions allowed:** record AEs, generate FDA MedWatch report, order screenings.
- Tone: terminology-dense, mechanism-explicit, citation-linked.

## 3. Patient surface (engagement & harm reduction)
**Goal:** understandable, actionable, non-judgmental. **Audience:** patient/caregiver.
- **"What's in my regimen"** — plain-language list of meds + substances.
- **Plain-language risk cards** — e.g., *"Using heroin while taking lorazepam can dangerously
  slow your breathing. This is one of the most common causes of overdose. Talk to your
  prescriber, and ask about naloxone."* (Severity → color + plain words, reading level ≈ 6th
  grade; the *naloxone_candidacy* alert becomes a concrete, supportive prompt.)
- **Screening self-checks** — AUDIT/DAST/GAD-7/PHQ-9 as guided questionnaires; results framed
  as "things to discuss," never diagnoses.
- **Harm-reduction resources** — naloxone access, fentanyl/xylazine test strips, crisis lines
  — surfaced by the same alerts the physician sees, but as help rather than warnings.
- **Actions allowed:** view, self-screen, prepare questions for a visit. **Never** dosing
  advice or "stop/start" directives — those route to the clinician.

## 4. Same evidence, different rendering (example: patient #14, benzo + opioid)
| | Physician view | Patient view |
|---|---|---|
| Headline | `LIFE_THREATENING · levels 1,4,5,6,7 · very_high` | "Serious risk — please read" |
| Body | "Additive CNS/respiratory depression; FDA boxed warning (opioid+benzodiazepine); FAERS ROR signal; PD CNS-depression stack." | "Taking these together can slow your breathing to a dangerous level." |
| Action | "Consider taper/deprescribe; co-prescribe naloxone; document." | "Ask your provider about naloxone. Don't change doses on your own." |
| Provenance | per-level sources + citations | "Based on FDA warnings and reports of real cases." |

## 5. Implementation roadmap (web app today → dual-use)
The Next.js app (`PRISM/web`) currently implements the **physician** surface (8 pages). To
reach true dual-use:
1. **Role/auth layer** (patient vs clinician) gating actions + rendering mode.
2. **Patient-mode renderer**: a `PlainLanguage` component that maps cascade output →
   reading-level-appropriate cards (severity→color/words, alert→supportive prompt). The data
   is already there in the FastAPI `/check` response.
3. **Harm-reduction resource module** + locality-aware naloxone/test-strip links.
4. **Patient screening flow** (guided GAD-7/PHQ-9/AUDIT/DAST with the existing
   `run_*_screening` tools).
5. **Plain-language generation**: a curated template library (preferred for safety/
   reproducibility) and/or an LLM constrained to the cascade JSON (never free-form medical
   claims) — every patient string traceable to a cascade source.

## 6. Literature (patient-facing CDS & health communication)
- Grossman LV, et al. *Interventions to increase patient portal use.* JAMIA. 2019.
- Substance-use language: Kelly JF, Westerhoff CM. *Does it matter how we refer to
  individuals with substance-related conditions?* Int J Drug Policy. 2010 (stigma & wording).
- Harm reduction: Hawk M, et al. *Harm reduction principles for healthcare settings.* Harm
  Reduct J. 2017.
- Health literacy: CDC Clear Communication Index; Doak/Doak readability.
- Shared decision-making: Elwyn G, et al. *Shared decision making: a model for clinical
  practice.* J Gen Intern Med. 2012.
