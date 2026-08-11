"""Seed PRISM from Scenarios.docx + populate known_interactions.

Usage:
    python -m src.db.seed              # incremental load
    python -m src.db.seed --reset      # truncate everything first
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from docx import Document

from src.db.connection import cursor

# The real case document is clinical source material and is NOT distributed with the
# repository; it lives under PRISM/private/ (gitignored). Public clones should seed cases
# with `python -m src.db.load_scenarios` instead, which reads scenarios/scenarios_synthetic.json.
DOCX = Path(__file__).resolve().parents[2] / "private" / "Scenarios.docx"


# -------------------------------------------------------------------
# docx parsing
# -------------------------------------------------------------------

def strip_label(text: str, label: str) -> str:
    text = text.strip()
    if text.lower().startswith(label.lower()):
        text = text[len(label):].lstrip(": \n")
    return text


def split_bullets(cell_text: str) -> list[str]:
    out = []
    for line in cell_text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.endswith(":") and len(line) < 40:
            continue
        if line.startswith("-"):
            line = line[1:].strip()
        if line:
            out.append(line)
    return out


def parse_case(table_rows: list[list[str]], base: int) -> dict:
    case_num = strip_label(table_rows[base][0], "Case Number")
    age = strip_label(table_rows[base][1], "Age")
    sex = strip_label(table_rows[base][2], "Sex")
    return {
        "case_num": case_num,
        "age": age,
        "sex": sex,
        "psych_dx": split_bullets(strip_label(table_rows[base + 1][0], "Psychiatric Diagnoses")),
        "meds": split_bullets(strip_label(table_rows[base + 2][0], "Medications")),
        "substances": split_bullets(strip_label(table_rows[base + 3][0], "Substances")),
        "concern": split_bullets(strip_label(table_rows[base + 4][0], "Clinical Concern")),
        "actions": split_bullets(strip_label(table_rows[base + 5][0], "Clinical Actions")),
    }


def load_cases() -> list[dict]:
    if not DOCX.exists():
        raise SystemExit(
            f"Case document not found: {DOCX}\n"
            "The real clinical scenarios are not distributed with this repository.\n"
            "To seed the 14 validation cases in a public clone, run:\n"
            "    python -m src.db.load_scenarios --replace\n"
            "which loads the synthetic set from scenarios/scenarios_synthetic.json.\n"
            "Reference data (interactions, safety flags) still loads via:\n"
            "    python -m src.db.seed --reference-only"
        )
    doc = Document(DOCX)
    table = doc.tables[0]
    rows = [[c.text for c in r.cells] for r in table.rows]
    return [parse_case(rows, 6 + i * 6) for i in range(14)]


# -------------------------------------------------------------------
# Categorization + parsing helpers
# -------------------------------------------------------------------

REMISSION_INDICATORS = (
    "in remission", "in full remission", "previously would",
    "sober for", "abstinent", "currently not smoking",
    "currently not using", "in recovery", "by history",
    "former use", "no longer using",
)


def detect_remission(line: str) -> bool:
    s = line.lower()
    return any(ind in s for ind in REMISSION_INDICATORS)


def categorize_substances(line: str) -> list[tuple[str, str]]:
    """Return list of (canonical_name, category) for a substance bullet."""
    s = line.lower()
    entries: list[tuple[str, str]] = []
    if any(t in s for t in ["beer", "alcohol", "drink", " wine", "fifth", " pint"]):
        entries.append(("alcohol", "alcohol"))
    if any(t in s for t in ["cannabis", "marijuana", "hash oil", "edible", "thc"]):
        entries.append(("cannabis", "cannabis"))
    if any(t in s for t in ["psilocybin", "peyote", "hallucinogen", "lsd", "mushroom"]):
        entries.append(("psilocybin", "hallucinogen"))
    # nicotine: rely on distinctive markers, not the bare word "smokes"
    if any(t in s for t in ["nicotine", "ppd", "cigarette"]):
        entries.append(("nicotine", "nicotine"))
    if "cocaine" in s:
        entries.append(("cocaine", "stimulant"))
    if "methamphet" in s:
        entries.append(("methamphetamine", "stimulant"))
    if "club drug" in s:
        entries.append(("unspecified_stimulant", "stimulant"))
    if any(t in s for t in ["benzo", "alprazolam", "clonazepam", "lorazepam", "diazepam"]):
        entries.append(("benzodiazepines", "benzodiazepine"))
    if any(t in s for t in ["oxycodone", "hydrocodone", "hydromorphone", "methadone",
                              "heroin", "opiate", "opioid", "fentanyl"]):
        entries.append(("opioids", "opioid"))
    if "phenibut" in s:
        entries.append(("phenibut", "novel"))
    if any(t in s for t in ["inhalant", "nitrous", "huffing", "whippet", "inhaled "]):
        entries.append(("inhalants", "inhalant"))
    return entries


_DOSE_RE = re.compile(r"^([0-9][0-9.,/-]*\s*(?:mg|mcg|g|units|%|ppd)\S*)\s*(.*)$", re.IGNORECASE)


DRUG_NORMALIZE = {
    "buproprion": "bupropion",       # common typo in source
    "buproprion xl": "bupropion",
    "lithium er": "lithium",
    "valproic acid er": "valproic acid",
    "haloperidol decanoate": "haloperidol",
    "lisdexamphetamine": "lisdexamphetamine",
    "propanolol": "propranolol",     # source typo
}

SKIP_FIRST_WORDS = {"daily", "weekly", "monthly", "nightly", "bid", "tid", "qid",
                    "prn", "qhs", "hs"}


_SUFFIX_RE = re.compile(r"\s+(er|xl|xr|sr|cr|ir|odt|dr|la|xt)$", re.IGNORECASE)


def normalize_drug(name: str) -> str:
    n = name.strip().lower()
    n = _SUFFIX_RE.sub("", n)
    return DRUG_NORMALIZE.get(n, n)


def parse_medication(line: str) -> dict | None:
    line = line.strip()
    if not line:
        return None
    # Skip supplement headers and "see below" sentinels
    low = line.lower()
    if low.startswith(("supplements:", "supplement:", "see below")) or ":" in line[:20]:
        return None
    first = low.split(None, 1)[0]
    if first in SKIP_FIRST_WORDS:
        return None

    m = re.match(r"^([A-Za-z][A-Za-z0-9/\- ]*?)\s+(\d.*)$", line)
    if m:
        drug = normalize_drug(m.group(1))
        rest = m.group(2).strip()
        dose_m = _DOSE_RE.match(rest)
        if dose_m:
            return {"drug_name": drug[:100], "dose": dose_m.group(1).strip()[:50],
                    "frequency": (dose_m.group(2).strip() or None) and dose_m.group(2).strip()[:50]}
        return {"drug_name": drug[:100], "dose": None, "frequency": rest[:50] or None}
    # No digit (e.g., "phenibut PRN", "Trelegy daily"): first token = drug, rest = frequency
    parts = line.split(None, 1)
    drug = normalize_drug(parts[0])
    freq = parts[1][:50] if len(parts) > 1 else None
    return {"drug_name": drug[:100], "dose": None, "frequency": freq}


def normalize_age(age_text: str) -> str:
    """Map 'early 30s' / 'late 70s' to a stable age_group string."""
    a = age_text.lower().strip()
    m = re.search(r"(early|late|mid)\s*(\d0)s", a)
    if not m:
        return age_text[:20]
    band = m.group(1)
    decade = int(m.group(2))
    if band == "early":
        return f"{decade}-{decade+4}"
    if band == "late":
        return f"{decade+5}-{decade+9}"
    return f"{decade}-{decade+9}"


# -------------------------------------------------------------------
# Known interactions seed
# -------------------------------------------------------------------

INTERACTIONS = [
    # (drug, substance, severity, mechanism, clinical_effect, evidence_level, evidence_source)
    # --- Case 1 (sertraline + heavy EtOH + cannabis + psilocybin)
    ("sertraline", "alcohol", "moderate", "Additive CNS depression", "Sedation, mood disinhibition, possible worsening of depression", "A", "drug_label"),
    ("sertraline", "cannabis", "minor", "Variable serotonergic + CYP interaction", "Mild sedation, possible anxiety", "C", "literature"),
    ("sertraline", "psilocybin", "moderate", "Serotonergic enhancement / blunting", "Reduced psilocybin effect; theoretical serotonin syndrome risk", "C", "literature"),
    ("trazodone", "alcohol", "major", "Additive CNS depression", "Profound sedation, respiratory depression", "A", "drug_label"),
    ("atorvastatin", "alcohol", "moderate", "Hepatotoxicity", "Elevated transaminases, rhabdomyolysis risk with heavy use", "A", "drug_label"),
    ("metoprolol", "alcohol", "moderate", "Additive hypotension", "Orthostasis, falls risk", "B", "literature"),
    # --- Case 2 (fluoxetine + gabapentin + hydroxyzine; cannabis many/day, EtOH)
    ("fluoxetine", "alcohol", "moderate", "Additive CNS depression; serotonergic", "Sedation, mood lability", "A", "drug_label"),
    ("fluoxetine", "cannabis", "moderate", "CYP-mediated; serotonergic", "Variable sedation, anxiety risk", "C", "literature"),
    ("gabapentin", "alcohol", "major", "Additive CNS and respiratory depression", "Overdose risk; respiratory depression", "A", "drug_label"),
    ("gabapentin", "cannabis", "moderate", "Additive sedation", "Increased somnolence, cognitive impairment", "B", "literature"),
    ("gabapentin", "opioids", "major", "Additive respiratory depression (boxed warning)", "Respiratory depression, overdose death", "A", "drug_label"),
    ("hydroxyzine", "alcohol", "major", "Additive CNS depression", "Profound sedation, impaired psychomotor", "A", "drug_label"),
    ("hydroxyzine", "cannabis", "moderate", "Additive sedation/anticholinergic", "Sedation, cognitive impairment", "B", "literature"),
    # --- Case 3 (valproate + haloperidol; wine; planning pregnancy)
    ("valproic acid", "alcohol", "major", "Hepatotoxicity; additive CNS", "Elevated transaminases, sedation", "A", "drug_label"),
    ("haloperidol", "alcohol", "major", "Additive CNS depression; EPS risk", "Sedation, dystonia, falls", "A", "drug_label"),
    # --- Case 4 (risperidone + gabapentin; cocaine, alcohol, club drugs, inhalants)
    ("risperidone", "alcohol", "major", "Additive CNS depression", "Sedation, orthostasis", "A", "drug_label"),
    ("risperidone", "cocaine", "major", "Antagonistic dopaminergic; cardiac strain", "Reduced antipsychotic efficacy; arrhythmia risk", "B", "literature"),
    ("risperidone", "unspecified_stimulant", "major", "Antagonistic; cardiac strain", "Reduced efficacy; cardiotoxicity", "C", "literature"),
    ("risperidone", "inhalants", "major", "Additive CNS/cardiac toxicity", "Cognitive decline, arrhythmia", "C", "literature"),
    # --- Case 5 (elderly: quetiapine + gabapentin + carbidopa/levodopa + metoprolol; 6 beers/night)
    ("quetiapine", "alcohol", "major", "Additive CNS depression", "Profound sedation, respiratory depression", "A", "drug_label"),
    ("carbidopa/levodopa", "alcohol", "moderate", "Increased orthostasis", "Falls risk in elderly", "B", "literature"),
    # --- Case 6 (amantadine + aripiprazole + levetiracetam + lamotrigine + phenibut; cannabis many/day, street benzos)
    ("aripiprazole", "cannabis", "moderate", "Variable activation/sedation", "Unpredictable mood/cognition", "C", "literature"),
    ("aripiprazole", "benzodiazepines", "moderate", "Additive CNS depression", "Sedation, falls", "A", "drug_label"),
    ("amantadine", "alcohol", "moderate", "Additive CNS depression", "Somnolence, dizziness", "B", "literature"),
    ("levetiracetam", "alcohol", "moderate", "Additive CNS; lowered seizure threshold on withdrawal", "Sedation, withdrawal-related seizure", "A", "drug_label"),
    ("lamotrigine", "alcohol", "moderate", "Additive CNS; hepatic effects", "Sedation, ataxia", "B", "literature"),
    ("phenibut", "benzodiazepines", "major", "Additive GABAergic depression", "Severe respiratory depression, coma", "C", "case_report"),
    # --- Case 7 (citalopram + lisdexamphetamine + prazosin + hydroxyzine; cannabis nightly, EtOH weekends)
    ("citalopram", "alcohol", "moderate", "Additive CNS; QT in heavy use", "Sedation; QT prolongation", "A", "drug_label"),
    ("citalopram", "cannabis", "minor", "Variable", "Mild sedation", "C", "literature"),
    ("lisdexamphetamine", "alcohol", "major", "Cardiovascular strain; masked intoxication", "Hypertension, arrhythmia, missed intox signs", "A", "drug_label"),
    ("lisdexamphetamine", "cannabis", "moderate", "Opposing CNS; cardiac strain", "Variable cognition; cardiac demand", "B", "literature"),
    ("prazosin", "alcohol", "major", "Severe additive hypotension", "Syncope, falls", "A", "drug_label"),
    # --- Case 8 (desvenlafaxine + mirtazapine + simvastatin; alcohol up to 8/wk)
    ("desvenlafaxine", "alcohol", "moderate", "Additive CNS; serotonergic", "Sedation, mood lability", "A", "drug_label"),
    ("mirtazapine", "alcohol", "major", "Profound additive CNS depression", "Severe sedation, respiratory risk", "A", "drug_label"),
    ("simvastatin", "alcohol", "moderate", "Hepatotoxicity", "Elevated transaminases, rhabdomyolysis risk", "A", "drug_label"),
    # --- Case 9 (bupropion + quetiapine + propranolol; daily cocaine, alcohol; AST 245)
    ("bupropion", "cocaine", "major", "Lowered seizure threshold; sympathomimetic synergy", "Seizure, hypertensive crisis", "A", "drug_label"),
    ("bupropion", "alcohol", "major", "Lowered seizure threshold (esp. withdrawal)", "Seizure risk", "A", "drug_label"),
    ("quetiapine", "cocaine", "moderate", "Dopaminergic antagonism; cardiac strain", "Reduced antipsychotic efficacy, arrhythmia", "B", "literature"),
    ("propranolol", "cocaine", "major", "Unopposed alpha stimulation", "Severe hypertension, coronary vasospasm, MI", "A", "drug_label"),
    # --- Case 10 (lithium + gabapentin + trazodone + propranolol; cannabis many/day)
    ("lithium", "cannabis", "moderate", "Variable renal clearance effects", "Variable lithium levels, toxicity risk", "C", "literature"),
    ("trazodone", "cannabis", "moderate", "Additive sedation", "Profound somnolence", "B", "literature"),
    # --- Case 11 (insulin + duloxetine + clonazepam; cannabis edibles 1-2 nightly)
    ("duloxetine", "cannabis", "moderate", "Additive CNS; serotonergic", "Sedation, mood effects", "B", "literature"),
    ("clonazepam", "cannabis", "major", "Additive CNS depression", "Profound sedation, fall risk", "A", "drug_label"),
    # --- Case 12 (bupropion + mirtazapine; daily street opioids, cannabis)
    ("bupropion", "opioids", "major", "Lowered seizure threshold", "Severe seizure risk", "A", "drug_label"),
    ("mirtazapine", "opioids", "major", "Additive CNS/respiratory depression", "Respiratory depression, overdose", "A", "drug_label"),
    ("mirtazapine", "cannabis", "moderate", "Additive sedation", "Profound somnolence", "B", "literature"),
    ("bupropion", "cannabis", "moderate", "Variable activation; possible seizure threshold effects", "Anxiety, insomnia", "C", "literature"),
    # --- Case 14 (quetiapine + escitalopram; street benzos+opiates, cannabis)
    ("quetiapine", "benzodiazepines", "major", "Additive CNS/respiratory depression", "Respiratory depression, overdose", "A", "drug_label"),
    ("quetiapine", "opioids", "major", "Additive CNS/respiratory depression", "Respiratory depression, overdose", "A", "drug_label"),
    ("quetiapine", "cannabis", "moderate", "Additive sedation", "Profound sedation, falls", "B", "literature"),
    ("escitalopram", "alcohol", "moderate", "Additive CNS; serotonergic", "Sedation, mood lability", "A", "drug_label"),
    ("escitalopram", "cannabis", "minor", "Variable serotonergic", "Mild sedation", "C", "literature"),
    ("escitalopram", "benzodiazepines", "moderate", "Additive CNS depression", "Sedation, cognitive impairment", "B", "literature"),
    ("escitalopram", "opioids", "moderate", "Additive CNS depression; serotonergic with some opioids", "Sedation, respiratory risk", "B", "literature"),
]


# -------------------------------------------------------------------
# Drug-drug interactions (use known_interactions with both columns as drugs)
# -------------------------------------------------------------------
DRUG_DRUG = [
    # SSRI + trazodone (serotonin)
    ("sertraline", "trazodone", "moderate", "Serotonergic synergy", "Serotonin syndrome risk; sedation", "B", "literature"),
    ("escitalopram", "trazodone", "moderate", "Serotonergic synergy", "Serotonin syndrome risk; sedation", "B", "literature"),
    ("citalopram", "trazodone", "moderate", "Serotonergic synergy", "Serotonin syndrome risk; QT additive", "B", "literature"),
    ("fluoxetine", "trazodone", "moderate", "Serotonergic synergy + CYP2D6 inhibition", "Serotonin syndrome risk; increased trazodone levels", "A", "drug_label"),
    # SSRI + SNRI / dual antidepressant
    ("desvenlafaxine", "mirtazapine", "minor", "Intentional 'rocket fuel' combo; serotonergic + alpha-2 noradrenergic", "Generally safe; monitor BP, sedation", "B", "literature"),
    ("bupropion", "mirtazapine", "minor", "Complementary mechanisms; rarely problematic", "Generally safe; rare seizure", "B", "literature"),
    # Bupropion + seizure-threshold lowering
    ("bupropion", "quetiapine", "moderate", "Both lower seizure threshold; CYP2D6 inhibition by bupropion raises quetiapine exposure", "Seizure risk; sedation; QT", "A", "drug_label"),
    ("bupropion", "trazodone", "moderate", "Both lower seizure threshold", "Seizure risk", "B", "literature"),
    # Antipsychotic combos
    ("haloperidol", "valproic acid", "moderate", "Additive sedation; haloperidol level changes possible", "Sedation; monitor levels", "B", "literature"),
    ("quetiapine", "trazodone", "moderate", "Additive CNS depression and QT prolongation", "Profound sedation; QT risk", "B", "literature"),
    # Anticholinergic burden (elderly)
    ("hydroxyzine", "trazodone", "moderate", "Additive anticholinergic + sedation", "Sedation; falls; delirium in elderly", "B", "literature"),
    ("hydroxyzine", "quetiapine", "moderate", "Additive anticholinergic + sedation", "Sedation; falls; delirium in elderly", "B", "literature"),
    # Beta blocker + clonidine
    ("propranolol", "clonidine", "major", "Risk of rebound hypertension if clonidine withdrawn while on beta blocker", "Severe rebound hypertension", "A", "drug_label"),
    # Lithium + NSAID / diuretic
    ("lithium", "ibuprofen", "major", "NSAIDs reduce renal lithium clearance", "Lithium toxicity", "A", "drug_label"),
    ("lithium", "diclofenac", "major", "NSAIDs reduce renal lithium clearance", "Lithium toxicity", "A", "drug_label"),
    # Citalopram QT + others
    ("citalopram", "quetiapine", "moderate", "Additive QT prolongation", "Torsades risk in susceptible patients", "B", "literature"),
    # Stimulant + SSRI / SNRI (cardiovascular)
    ("lisdexamphetamine", "citalopram", "moderate", "Cardiac strain; serotonergic synergy theoretical", "Hypertension; rare serotonin effects", "C", "literature"),
]


# -------------------------------------------------------------------
# Drug-level safety flags (teratogens, BEERS-elderly, hepatotox, QT, seizure)
# -------------------------------------------------------------------
import json as _json

SAFETY_FLAGS = [
    # (drug, flag_type, severity, description, applies_when, evidence)
    # Teratogens
    ("valproic acid", "teratogen", "major", "Highest-risk antiepileptic for major congenital malformations and neurodevelopmental impairment. Contraindicated when pregnancy is possible unless no alternative.", {"pregnancy": True, "planning_pregnancy": True}, "A"),
    ("lithium", "teratogen", "moderate", "Ebstein anomaly risk in first trimester; lithium levels shift with pregnancy physiology.", {"pregnancy": True, "planning_pregnancy": True}, "A"),
    ("carbamazepine", "teratogen", "major", "Neural tube defects; craniofacial; developmental delay.", {"pregnancy": True, "planning_pregnancy": True}, "A"),
    ("topiramate", "teratogen", "major", "Oral cleft; small-for-gestational-age.", {"pregnancy": True, "planning_pregnancy": True}, "A"),
    ("paroxetine", "teratogen", "moderate", "Cardiac defects (atrial/ventricular septal).", {"pregnancy": True, "planning_pregnancy": True}, "B"),
    ("haloperidol", "teratogen", "moderate", "Limited data; D2 antagonism can disrupt fetal brain development; depot formulations especially concerning.", {"pregnancy": True, "planning_pregnancy": True}, "C"),
    ("benzoyl peroxide", "teratogen", "minor", "Topical; minimal systemic absorption but caution advised.", {"pregnancy": True}, "C"),
    # BEERS / elderly
    ("diphenhydramine", "beers", "major", "Strongly anticholinergic; avoid in elderly. Sedation, confusion, falls, urinary retention.", {"min_age": 65}, "A"),
    ("hydroxyzine", "beers", "moderate", "Anticholinergic; sedation in elderly.", {"min_age": 65}, "A"),
    ("oxybutynin", "beers", "major", "Anticholinergic burden; cognitive decline risk in elderly.", {"min_age": 65}, "A"),
    ("clonazepam", "beers", "major", "Long-acting benzo; falls, fractures, delirium in elderly.", {"min_age": 65}, "A"),
    ("alprazolam", "beers", "major", "Benzo; falls, fractures, delirium in elderly.", {"min_age": 65}, "A"),
    ("lorazepam", "beers", "major", "Benzo; falls, delirium in elderly. Preferred over longer-acting if benzo needed.", {"min_age": 65}, "A"),
    ("diazepam", "beers", "major", "Long-acting benzo with active metabolites; avoid in elderly.", {"min_age": 65}, "A"),
    ("amitriptyline", "beers", "major", "Anticholinergic TCA; avoid in elderly.", {"min_age": 65}, "A"),
    ("zolpidem", "beers", "moderate", "Sedative-hypnotic; falls risk in elderly.", {"min_age": 65}, "A"),
    # Hepatotoxic (relevant given case 9 AST/ALT)
    ("valproic acid", "hepatotox", "moderate", "Idiosyncratic hepatotoxicity; monitor LFTs.", {}, "A"),
    ("atorvastatin", "hepatotox", "moderate", "Transaminase elevation; combined with heavy alcohol increases risk.", {}, "A"),
    ("simvastatin", "hepatotox", "moderate", "Transaminase elevation; combined with heavy alcohol increases risk.", {}, "A"),
    ("acetaminophen", "hepatotox", "major", "Dose-dependent hepatotoxicity; major risk above 4g/day or with alcohol.", {}, "A"),
    # QT prolongation
    ("citalopram", "qt", "moderate", "Dose-dependent QT prolongation; max 20mg in elderly, 40mg otherwise.", {}, "A"),
    ("escitalopram", "qt", "minor", "Mild QT prolongation; lower risk than citalopram.", {}, "B"),
    ("quetiapine", "qt", "moderate", "QT prolongation, especially at higher doses.", {}, "A"),
    ("haloperidol", "qt", "moderate", "QT prolongation, especially IV.", {}, "A"),
    ("trazodone", "qt", "minor", "Mild QT effect; usually clinically insignificant.", {}, "B"),
    # Seizure threshold
    ("bupropion", "seizure_threshold", "major", "Dose-dependent seizure risk; avoid in active EtOH withdrawal, anorexia/bulimia.", {}, "A"),
    ("tramadol", "seizure_threshold", "moderate", "Lowers seizure threshold.", {}, "A"),

    # --- Initiation cautions: fire when starting the drug AND a patient-state condition is met ---
    ("lisdexamphetamine", "initiation_caution", "major",
     "Schedule II stimulant: high diversion/misuse risk when patient has active stimulant use disorder. "
     "Consider non-stimulant alternative (atomoxetine, guanfacine, viloxazine) or contingency-management framework.",
     {"active_substance_category": "stimulant"}, "A"),
    ("lisdexamphetamine", "initiation_caution", "major",
     "Stimulants can precipitate or worsen substance-induced psychotic disorder. Stabilize psychosis first; "
     "reassess need after sustained abstinence and resolution of psychotic symptoms.",
     {"diagnosis_contains": ["substance induced psychotic", "psychosis", "unspecified psychosis"]}, "A"),
    ("methylphenidate", "initiation_caution", "major",
     "Schedule II stimulant: diversion/misuse risk with active stimulant use disorder.",
     {"active_substance_category": "stimulant"}, "A"),
    ("aripiprazole", "initiation_caution", "moderate",
     "Partial D2 agonist: may cause activation/agitation when co-administered with stimulants (Rx or street). "
     "If antipsychotic needed alongside stimulant, full antagonist (risperidone, olanzapine) often preferred.",
     {"active_substance_category": "stimulant"}, "B"),
    ("risperidone", "initiation_caution", "minor",
     "Full D2 antagonist may blunt prescribed stimulant efficacy; clinical benefit usually outweighs in psychotic disorders.",
     {"active_substance_category": "stimulant"}, "C"),
    ("mirtazapine", "initiation_caution", "minor",
     "Generally low-abuse-potential adjunct in SUD; monitor weight, sedation, and serotonergic burden if combined with other antidepressants.",
     {"active_substance_category": "stimulant"}, "C"),
    ("clonazepam", "initiation_caution", "major",
     "Initiating long-acting benzo in active SUD carries high diversion and overdose risk; "
     "prefer non-benzo anxiolytic (gabapentin, hydroxyzine, prazosin) or short-course only.",
     {"active_substance_category": ["benzodiazepine", "opioid", "stimulant", "alcohol"]}, "A"),
    ("alprazolam", "initiation_caution", "major",
     "Short-acting high-potency benzo: highest abuse liability of any benzo. Avoid initiating in active SUD.",
     {"active_substance_category": ["benzodiazepine", "opioid", "stimulant", "alcohol"]}, "A"),
    ("lorazepam", "initiation_caution", "moderate",
     "Initiating benzo in active SUD: diversion risk. Short-course only with clear taper plan.",
     {"active_substance_category": ["benzodiazepine", "opioid", "stimulant", "alcohol"]}, "A"),
    ("bupropion", "initiation_caution", "major",
     "Avoid initiating bupropion during active alcohol use disorder with potential for withdrawal — seizure risk.",
     {"diagnosis_contains": ["alcohol use disorder", "alcohol dependence"]}, "A"),
    ("valproic acid", "initiation_caution", "major",
     "Avoid initiating in women of reproductive potential unless contraception confirmed AND no acceptable alternative; teratogen.",
     {"sex": "F", "age_min": 12, "age_max": 50}, "A"),

    # --- Anticholinergic Cognitive Burden (ACB) scores ---
    # Score 3 = strong (cross blood-brain barrier, well-established cognitive risk)
    ("oxybutynin", "anticholinergic", "major", "Strong antimuscarinic — high cognitive risk in elderly.", {"acb_score": 3}, "A"),
    ("diphenhydramine", "anticholinergic", "major", "Strong antimuscarinic; sedation, confusion, falls.", {"acb_score": 3}, "A"),
    ("hydroxyzine", "anticholinergic", "major", "Strong antimuscarinic; sedation in elderly.", {"acb_score": 3}, "A"),
    ("amitriptyline", "anticholinergic", "major", "TCA — strong antimuscarinic; avoid in elderly.", {"acb_score": 3}, "A"),
    ("doxepin", "anticholinergic", "major", "TCA — strong antimuscarinic (low-dose insomnia use may differ).", {"acb_score": 3}, "A"),
    ("paroxetine", "anticholinergic", "major", "Most antimuscarinic SSRI.", {"acb_score": 3}, "A"),
    ("clozapine", "anticholinergic", "major", "Strong antimuscarinic; hypersalivation paradoxically common.", {"acb_score": 3}, "A"),
    ("promethazine", "anticholinergic", "major", "Strong antimuscarinic antihistamine/antiemetic.", {"acb_score": 3}, "A"),
    ("chlorpheniramine", "anticholinergic", "major", "Strong antimuscarinic OTC antihistamine.", {"acb_score": 3}, "A"),
    ("cyproheptadine", "anticholinergic", "major", "Strong antimuscarinic antihistamine.", {"acb_score": 3}, "A"),
    # Score 2 = moderate
    ("olanzapine", "anticholinergic", "moderate", "Moderate antimuscarinic.", {"acb_score": 2}, "A"),
    ("carbamazepine", "anticholinergic", "moderate", "Moderate antimuscarinic.", {"acb_score": 2}, "B"),
    ("cyclobenzaprine", "anticholinergic", "moderate", "Moderate antimuscarinic muscle relaxant.", {"acb_score": 2}, "B"),
    ("loxapine", "anticholinergic", "moderate", "Moderate antimuscarinic.", {"acb_score": 2}, "B"),
    # Score 1 = mild
    ("quetiapine", "anticholinergic", "minor", "Mild antimuscarinic at low doses; moderate at >200mg.", {"acb_score": 1}, "B"),
    ("mirtazapine", "anticholinergic", "minor", "Mild antimuscarinic.", {"acb_score": 1}, "B"),
    ("trazodone", "anticholinergic", "minor", "Mild antimuscarinic.", {"acb_score": 1}, "B"),
    ("duloxetine", "anticholinergic", "minor", "Mild antimuscarinic.", {"acb_score": 1}, "B"),
    ("citalopram", "anticholinergic", "minor", "Mild antimuscarinic.", {"acb_score": 1}, "B"),
    ("escitalopram", "anticholinergic", "minor", "Mild antimuscarinic.", {"acb_score": 1}, "B"),
    ("loratadine", "anticholinergic", "minor", "Mild antimuscarinic.", {"acb_score": 1}, "B"),
    ("cetirizine", "anticholinergic", "minor", "Mild antimuscarinic.", {"acb_score": 1}, "B"),
    ("ranitidine", "anticholinergic", "minor", "Mild antimuscarinic.", {"acb_score": 1}, "B"),
    ("warfarin", "anticholinergic", "minor", "Mild antimuscarinic.", {"acb_score": 1}, "B"),
    ("risperidone", "anticholinergic", "minor", "Mild antimuscarinic.", {"acb_score": 1}, "B"),

    # --- Baseline labs required before starting ---
    ("lithium", "baseline_required", "moderate",
     "Obtain baseline TSH, BMP (Cr, eGFR, Na, K) and pregnancy test before starting lithium.",
     {"baseline_labs": ["TSH", "CR", "EGFR", "NA", "K"]}, "A"),
    ("valproic acid", "baseline_required", "moderate",
     "Obtain baseline CBC, LFTs (AST, ALT) and pregnancy test before starting valproic acid.",
     {"baseline_labs": ["AST", "ALT", "HGB"]}, "A"),
    ("carbamazepine", "baseline_required", "moderate",
     "Obtain baseline CBC, LFTs and Na before starting; carbamazepine causes hyponatremia, agranulocytosis.",
     {"baseline_labs": ["AST", "ALT", "NA", "HGB"]}, "A"),
    ("clozapine", "baseline_required", "major",
     "Obtain baseline ANC and metabolic panel; enroll patient in REMS; weekly ANC monitoring required.",
     {"baseline_labs": ["HGB", "AST", "ALT"]}, "A"),
    ("atorvastatin", "baseline_required", "minor",
     "Obtain baseline LFTs before starting statin therapy.",
     {"baseline_labs": ["AST", "ALT"]}, "B"),
    ("metformin", "baseline_required", "moderate",
     "Obtain baseline Cr/eGFR; avoid if eGFR < 30; reassess if eGFR 30-45.",
     {"baseline_labs": ["CR", "EGFR"]}, "A"),
]


PREGNANCY_STATE = {
    # case_num -> (is_pregnant, planning_pregnancy)
    "03": (False, True),  # "she wants to become pregnant"
}


# -------------------------------------------------------------------
# Lab reference ranges and parser
# -------------------------------------------------------------------

LAB_REFERENCE = {
    # canonical_name: (uln, lln, unit)
    "AST":             (40.0,   10.0,  "U/L"),
    "ALT":             (56.0,    7.0,  "U/L"),
    "ALP":             (130.0,  44.0,  "U/L"),
    "GGT":             (60.0,    8.0,  "U/L"),
    "TBILI":           (1.2,     0.1,  "mg/dL"),
    "K":               (5.0,     3.5,  "mEq/L"),
    "NA":              (145.0, 135.0,  "mEq/L"),
    "MG":              (2.2,     1.7,  "mg/dL"),
    "CR":              (1.3,     0.6,  "mg/dL"),
    "EGFR":            (120.0,  60.0,  "mL/min"),
    "HGB":             (17.0,   12.0,  "g/dL"),
    "TSH":             (4.5,     0.4,  "mIU/L"),
    "A1C":             (5.7,     4.0,  "%"),
    "LITHIUM_LEVEL":   (1.2,     0.6,  "mEq/L"),
    "CIWA":            (10.0,    0.0,  "score"),  # CIWA >= 8-10 is moderate withdrawal
}

# Aliases for parsing
LAB_ALIAS = {
    "ast": "AST",
    "alt": "ALT",
    "alp": "ALP",
    "ggt": "GGT",
    "tbili": "TBILI", "total bilirubin": "TBILI", "bili": "TBILI",
    "k": "K", "potassium": "K",
    "na": "NA", "sodium": "NA",
    "mg": "MG", "magnesium": "MG",
    "cr": "CR", "creatinine": "CR",
    "egfr": "EGFR", "gfr": "EGFR",
    "hgb": "HGB", "hb": "HGB", "hemoglobin": "HGB",
    "tsh": "TSH",
    "a1c": "A1C", "hba1c": "A1C",
    "lithium level": "LITHIUM_LEVEL", "li level": "LITHIUM_LEVEL",
    "ciwa": "CIWA",
}

# Match lab name + numeric value: "AST 245", "ALT: 98", "K=3.2", "CIWA 15"
_LAB_RE = re.compile(
    r"\b(AST|ALT|ALP|GGT|TBILI|bili|total\s+bilirubin|K|potassium|"
    r"Na|sodium|Mg|magnesium|Cr|creatinine|eGFR|GFR|Hgb|Hb|hemoglobin|"
    r"TSH|A1c|HbA1c|lithium\s+level|Li\s+level|CIWA)\s*[:=]?\s*(\d+(?:\.\d+)?)",
    re.IGNORECASE,
)


def classify_lab(value: float, uln: float, lln: float) -> str:
    if value > 3 * uln:
        return "critical_high"
    if value > uln:
        return "high"
    if value < 0.5 * lln:
        return "critical_low"
    if value < lln:
        return "low"
    return "normal"


def extract_labs(text: str) -> list[dict]:
    """Pull (lab_name, value) pairs from a free-text bullet."""
    out = []
    for raw_name, raw_val in _LAB_RE.findall(text):
        key = LAB_ALIAS.get(raw_name.lower().strip())
        if not key:
            continue
        try:
            val = float(raw_val)
        except ValueError:
            continue
        uln, lln, unit = LAB_REFERENCE[key]
        flag = classify_lab(val, uln, lln)
        out.append({"lab_name": key, "value": val, "unit": unit,
                    "uln": uln, "lln": lln, "abnormal_flag": flag})
    return out


# -------------------------------------------------------------------
# Substance-substance interactions (stored in known_interactions; the
# JOIN driver is substance_use<->substance_use within the same patient)
# -------------------------------------------------------------------
SUBSTANCE_SUBSTANCE = [
    # Deadly depressant triangles
    ("alcohol", "benzodiazepines", "major", "Additive GABAergic CNS/respiratory depression",
     "Profound respiratory depression, fatal overdose risk", "A", "drug_label"),
    ("alcohol", "opioids", "major", "Additive CNS/respiratory depression",
     "Profound respiratory depression, fatal overdose risk", "A", "drug_label"),
    ("benzodiazepines", "opioids", "major", "Additive CNS/respiratory depression (FDA boxed warning)",
     "Profound respiratory depression, fatal overdose risk", "A", "drug_label"),
    # Stimulant + depressant
    ("cocaine", "alcohol", "major", "Hepatic transesterification produces cocaethylene",
     "Cocaethylene is longer-acting, more cardiotoxic and hepatotoxic than either alone; "
     "markedly elevated MI/sudden-death risk", "A", "literature"),
    ("cocaine", "opioids", "major", "Speedball: opposing CNS effects mask opioid respiratory depression",
     "Sudden respiratory arrest when stimulant wears off; severe cardiac strain", "A", "literature"),
    ("methamphetamine", "opioids", "major", "Speedball-pattern; opposing CNS effects",
     "Respiratory arrest risk; severe cardiac strain", "A", "literature"),
    ("methamphetamine", "alcohol", "moderate", "Cardiac strain; dehydration; masked intoxication",
     "Hypertension, arrhythmia, missed signs of severe intox", "B", "literature"),
    # Stimulant + stimulant
    ("methamphetamine", "cocaine", "major", "Compound sympathomimetic load",
     "Severe hypertension, hyperthermia, arrhythmia, stroke risk", "A", "literature"),
    ("cocaine", "cannabis", "moderate", "Compound cardiac strain; opposing CNS effects",
     "Tachycardia, hypertension, anxiety", "B", "literature"),
    ("cocaine", "nicotine", "moderate", "Vasoconstriction synergy",
     "Coronary vasospasm, MI risk", "B", "literature"),
    # Serotonergic
    ("methamphetamine", "psilocybin", "moderate", "Serotonergic synergy",
     "Theoretical serotonin syndrome; hyperthermia, agitation", "C", "literature"),
    # Hallucinogen interactions
    ("psilocybin", "alcohol", "moderate", "Unpredictable potentiation; alcohol may worsen anxiety/psychosis",
     "Bad trip risk; worsened anxiety in vulnerable patients", "C", "literature"),
    ("psilocybin", "cannabis", "minor", "Mild potentiation of psychedelic effects",
     "Usually well tolerated; rarely worsens panic", "C", "literature"),
    # Cannabis combinations
    ("cannabis", "alcohol", "moderate", "Additive cognitive/motor impairment",
     "Increased impairment; greening-out (nausea, dizziness)", "A", "literature"),
    ("cannabis", "opioids", "moderate", "Additive sedation; cannabis may modestly reduce opioid demand "
     "but also increases respiratory depression in heavy use",
     "Increased sedation, mixed respiratory effect", "B", "literature"),
    ("cannabis", "benzodiazepines", "moderate", "Additive CNS depression",
     "Increased sedation, cognitive impairment", "B", "literature"),
    # Phenibut (novel substance combos)
    ("phenibut", "alcohol", "major", "Heavy GABA-B agonism plus EtOH CNS depression",
     "Severe respiratory depression, fatal overdose risk", "C", "case_report"),
    ("phenibut", "benzodiazepines", "major", "GABA-B + GABA-A synergy",
     "Severe respiratory depression, coma", "C", "case_report"),
    ("phenibut", "opioids", "major", "GABAergic + mu-opioid synergy",
     "Respiratory depression, overdose risk", "C", "case_report"),
    # Inhalants
    ("inhalants", "alcohol", "major", "Cardiac sensitization to catecholamines + CNS depression",
     "Sudden sniffing death; arrhythmia risk; hepatotoxicity", "A", "literature"),
    ("inhalants", "cocaine", "major", "Compound cardiac sensitization",
     "Severe arrhythmia, sudden cardiac death risk", "B", "literature"),
]


EMERGING_PHENIBUT = [
    ("benzodiazepines", "Severe GABAergic respiratory depression and coma",
     ["case_report", "poison_control", "harm_reduction_forum"], "strong",
     "Phenibut is a GABA-B agonist; combined with benzodiazepine GABA-A activity causes profound respiratory depression"),
    ("opioids", "Synergistic respiratory depression",
     ["case_report", "harm_reduction_forum"], "moderate",
     "Concurrent GABAergic and mu-opioid depression; multiple fatal overdose case reports"),
    ("alcohol", "Severe respiratory depression and fatal overdose risk",
     ["case_report", "poison_control"], "strong",
     "Heavy GABA-B agonism plus EtOH CNS depression produces severe respiratory depression"),
]


# -------------------------------------------------------------------
# Inserts
# -------------------------------------------------------------------

def reset_tables(cur):
    cur.execute(
        "TRUNCATE patients, medications, substance_use, adverse_events, "
        "clinical_interventions, screening_results, alert_log, "
        "novel_substances, substance_mentions, emerging_interactions, "
        "evidence_trail, known_interactions, faers_signals, "
        "drug_safety_flags, lab_results "
        "RESTART IDENTITY CASCADE"
    )


def insert_cases(cur, cases: list[dict]) -> dict[str, int]:
    """Returns map of case_num -> patient_id."""
    pid_by_case: dict[str, int] = {}
    for case in cases:
        is_pregnant, planning = PREGNANCY_STATE.get(case["case_num"], (False, False))
        cur.execute(
            """
            INSERT INTO patients (first_name, last_name, sex, age_group,
                primary_diagnosis, is_pregnant, planning_pregnancy)
            VALUES (%s, 'Case', %s, %s, %s, %s, %s)
            RETURNING patient_id
            """,
            (f"Case_{case['case_num']}", case["sex"], normalize_age(case["age"]),
             "; ".join(case["psych_dx"]), is_pregnant, planning),
        )
        pid = cur.fetchone()["patient_id"]
        pid_by_case[case["case_num"]] = pid

        for med_line in case["meds"]:
            if not med_line or med_line.lower().startswith("none"):
                continue
            med = parse_medication(med_line)
            if not med or not med["drug_name"]:
                continue
            cur.execute(
                """
                INSERT INTO medications (patient_id, drug_name, dose, frequency, active)
                VALUES (%s, %s, %s, %s, TRUE)
                """,
                (pid, med["drug_name"], med["dose"], med["frequency"]),
            )

        for sub_line in case["substances"]:
            in_remission = detect_remission(sub_line)
            goal = "in_remission" if in_remission else None
            for name, cat in categorize_substances(sub_line):
                is_novel = cat == "novel"
                cur.execute(
                    """
                    INSERT INTO substance_use (patient_id, substance_name, substance_category,
                        frequency, goal, is_novel_substance, novel_substance_source)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (pid, name, cat, sub_line[:30], goal, is_novel,
                     "clinician_report" if is_novel else None),
                )

        for c in case["concern"]:
            cur.execute(
                """
                INSERT INTO adverse_events (patient_id, event_description, severity, reporter_type)
                VALUES (%s, %s, 'documented_concern', 'clinician')
                """,
                (pid, c),
            )
            for lab in extract_labs(c):
                cur.execute(
                    """
                    INSERT INTO lab_results (patient_id, lab_name, value, unit,
                        uln, lln, abnormal_flag, notes)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (pid, lab["lab_name"], lab["value"], lab["unit"],
                     lab["uln"], lab["lln"], lab["abnormal_flag"], c[:200]),
                )

        for a in case["actions"]:
            cur.execute(
                """
                INSERT INTO clinical_interventions (patient_id, intervention_type,
                    trigger_source, recommendation, action_taken)
                VALUES (%s, 'documented', 'clinician_action', %s, 'recorded')
                """,
                (pid, a),
            )
    return pid_by_case


def insert_known_interactions(cur):
    for row in INTERACTIONS + DRUG_DRUG + SUBSTANCE_SUBSTANCE:
        cur.execute(
            """
            INSERT INTO known_interactions (drug_name, substance_name, severity,
                mechanism, clinical_effect, evidence_level, evidence_source)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            row,
        )


def insert_safety_flags(cur):
    for drug, ftype, sev, desc, applies, ev in SAFETY_FLAGS:
        cur.execute(
            """
            INSERT INTO drug_safety_flags (drug_name, flag_type, severity,
                description, applies_when, evidence_level)
            VALUES (%s, %s, %s, %s, %s::jsonb, %s)
            """,
            (drug, ftype, sev, desc, _json.dumps(applies), ev),
        )


def insert_novel_and_emerging(cur):
    cur.execute(
        """
        INSERT INTO novel_substances (substance_name, aliases, substance_class,
            has_icd_code, has_fda_warning, detection_source, pharmacological_class,
            known_dangers, estimated_prevalence, status)
        VALUES ('phenibut', %s, 'designer_gaba_b', FALSE, FALSE, 'clinician_report',
            'GABA-B agonist (anxiolytic, nootropic)',
            'Severe respiratory depression with benzos/opioids/alcohol; physical dependence; protracted withdrawal',
            'emerging', 'monitoring')
        RETURNING novel_id
        """,
        (["phenybut", "noofen", "anvifen", "fenibut", "beta-phenyl-GABA"],),
    )
    novel_id = cur.fetchone()["novel_id"]
    for drug, effect, sources, conf, plausibility in EMERGING_PHENIBUT:
        cur.execute(
            """
            INSERT INTO emerging_interactions (novel_substance_id, drug_name,
                suspected_effect, source_count, sources, confidence_level,
                pharmacological_plausibility)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (novel_id, drug, effect, len(sources), sources, conf, plausibility),
        )


# -------------------------------------------------------------------
# Main
# -------------------------------------------------------------------

def main(reset: bool, reference_only: bool = False):
    # The curated knowledge base (interactions, safety flags, emerging substances) carries no
    # patient data, so it can always be loaded. The 14 cases require the private case
    # document; public clones seed those from scenarios/scenarios_synthetic.json instead.
    cases = [] if reference_only else load_cases()
    with cursor(commit=True) as cur:
        if reset:
            reset_tables(cur)
        pid_by_case = insert_cases(cur, cases) if cases else {}
        insert_known_interactions(cur)
        insert_safety_flags(cur)
        insert_novel_and_emerging(cur)

    if reference_only:
        print("Reference knowledge base loaded (no cases).")
        print("Seed the validation cases with: python -m src.db.load_scenarios --replace")
    else:
        print(f"Loaded {len(cases)} cases.")
        for c, pid in pid_by_case.items():
            print(f"  Case {c} -> patient_id {pid}")
    print(f"Inserted {len(INTERACTIONS)} drug-substance + {len(DRUG_DRUG)} drug-drug "
          f"+ {len(SUBSTANCE_SUBSTANCE)} substance-substance interactions.")
    print(f"Inserted {len(SAFETY_FLAGS)} drug safety flags (teratogen/BEERS/hepatotox/QT/seizure).")
    print(f"Registered 1 novel substance (phenibut) with {len(EMERGING_PHENIBUT)} emerging interaction candidates.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="Truncate tables before loading")
    ap.add_argument("--reference-only", action="store_true",
                    help="Load only the curated knowledge base; skip the private case document")
    args = ap.parse_args()
    main(args.reset, args.reference_only)
