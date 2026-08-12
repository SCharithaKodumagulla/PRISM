"""Run comprehensive interaction checks across all loaded patients
and produce a comparison report against documented clinician concerns.

Usage:
    python -m src.db.validate
"""

from __future__ import annotations

import re

from src.db.connection import cursor


def fetch_patients() -> list[dict]:
    with cursor() as cur:
        cur.execute("SELECT * FROM patients ORDER BY patient_id")
        return cur.fetchall()


def fetch_meds(pid: int) -> list[dict]:
    with cursor() as cur:
        cur.execute(
            "SELECT drug_name, dose, frequency FROM medications "
            "WHERE patient_id = %s AND active ORDER BY medication_id",
            (pid,),
        )
        return cur.fetchall()


def fetch_substances(pid: int) -> list[dict]:
    with cursor() as cur:
        cur.execute(
            "SELECT substance_name, substance_category, frequency, is_novel_substance "
            "FROM substance_use WHERE patient_id = %s ORDER BY substance_id",
            (pid,),
        )
        return cur.fetchall()


def fetch_concerns(pid: int) -> list[str]:
    with cursor() as cur:
        cur.execute(
            "SELECT event_description FROM adverse_events "
            "WHERE patient_id = %s AND severity = 'documented_concern' "
            "ORDER BY event_id",
            (pid,),
        )
        return [r["event_description"] for r in cur.fetchall()]


def fetch_actions(pid: int) -> list[str]:
    with cursor() as cur:
        cur.execute(
            "SELECT recommendation FROM clinical_interventions "
            "WHERE patient_id = %s ORDER BY intervention_id",
            (pid,),
        )
        return [r["recommendation"] for r in cur.fetchall()]


def check_drug_substance(pid: int) -> list[dict]:
    with cursor() as cur:
        cur.execute(
            """
            SELECT DISTINCT m.drug_name, s.substance_name, ki.severity, ki.mechanism,
                   ki.clinical_effect, ki.evidence_level,
                   CASE ki.severity
                     WHEN 'major' THEN 1 WHEN 'moderate' THEN 2 WHEN 'minor' THEN 3 ELSE 4
                   END AS sev_rank
            FROM medications m
            JOIN substance_use s ON s.patient_id = m.patient_id
            JOIN known_interactions ki
              ON LOWER(ki.drug_name) = LOWER(m.drug_name)
             AND LOWER(ki.substance_name) = LOWER(s.substance_name)
            WHERE m.patient_id = %s AND m.active
            ORDER BY sev_rank, m.drug_name
            """,
            (pid,),
        )
        return cur.fetchall()


def check_drug_drug(pid: int) -> list[dict]:
    """Drug-drug: pairs of the patient's active meds that match a known_interactions row
    where both sides are drug names (not substance categories)."""
    with cursor() as cur:
        cur.execute(
            """
            SELECT DISTINCT m1.drug_name AS drug_a, m2.drug_name AS drug_b,
                   ki.severity, ki.mechanism, ki.clinical_effect, ki.evidence_level,
                   CASE ki.severity
                     WHEN 'major' THEN 1 WHEN 'moderate' THEN 2 WHEN 'minor' THEN 3 ELSE 4
                   END AS sev_rank
            FROM medications m1
            JOIN medications m2 ON m1.patient_id = m2.patient_id AND m1.medication_id < m2.medication_id
            JOIN known_interactions ki
              ON (LOWER(ki.drug_name) = LOWER(m1.drug_name)
                  AND LOWER(ki.substance_name) = LOWER(m2.drug_name))
              OR (LOWER(ki.drug_name) = LOWER(m2.drug_name)
                  AND LOWER(ki.substance_name) = LOWER(m1.drug_name))
            WHERE m1.patient_id = %s AND m1.active AND m2.active
            ORDER BY sev_rank, m1.drug_name
            """,
            (pid,),
        )
        return cur.fetchall()


def check_pregnancy_risks(pid: int) -> list[dict]:
    """Surface teratogen flags when the patient is pregnant or planning."""
    with cursor() as cur:
        cur.execute(
            "SELECT is_pregnant, planning_pregnancy FROM patients WHERE patient_id = %s",
            (pid,),
        )
        row = cur.fetchone()
        if not row or not (row["is_pregnant"] or row["planning_pregnancy"]):
            return []
        state_key = "pregnancy" if row["is_pregnant"] else "planning_pregnancy"
        cur.execute(
            """
            SELECT m.drug_name, dsf.severity, dsf.description, dsf.evidence_level
            FROM medications m
            JOIN drug_safety_flags dsf
              ON LOWER(dsf.drug_name) = LOWER(m.drug_name)
             AND dsf.flag_type = 'teratogen'
             AND (dsf.applies_when ? %s OR dsf.applies_when ? 'pregnancy')
            WHERE m.patient_id = %s AND m.active
            ORDER BY
              CASE dsf.severity
                WHEN 'major' THEN 1 WHEN 'moderate' THEN 2 WHEN 'minor' THEN 3 ELSE 4
              END
            """,
            (state_key, pid),
        )
        return cur.fetchall()


def _age_low(age_group: str | None) -> int | None:
    """Extract the low end of an age_group string like '65-69'."""
    if not age_group:
        return None
    import re
    m = re.match(r"(\d+)", age_group)
    return int(m.group(1)) if m else None


def check_substance_substance(pid: int) -> list[dict]:
    """Pairs of the patient's actively-used substances that match a known interaction.
    Filters out substances flagged goal='in_remission'."""
    with cursor() as cur:
        cur.execute(
            """
            SELECT DISTINCT s1.substance_name AS sub_a, s2.substance_name AS sub_b,
                   ki.severity, ki.mechanism, ki.clinical_effect, ki.evidence_level,
                   CASE ki.severity
                     WHEN 'major' THEN 1 WHEN 'moderate' THEN 2 WHEN 'minor' THEN 3 ELSE 4
                   END AS sev_rank
            FROM substance_use s1
            JOIN substance_use s2 ON s2.patient_id = s1.patient_id
              AND s1.substance_id < s2.substance_id
              AND LOWER(s1.substance_name) <> LOWER(s2.substance_name)
            JOIN known_interactions ki
              ON (LOWER(ki.drug_name) = LOWER(s1.substance_name)
                  AND LOWER(ki.substance_name) = LOWER(s2.substance_name))
              OR (LOWER(ki.drug_name) = LOWER(s2.substance_name)
                  AND LOWER(ki.substance_name) = LOWER(s1.substance_name))
            WHERE s1.patient_id = %s
              AND (s1.goal IS NULL OR s1.goal <> 'in_remission')
              AND (s2.goal IS NULL OR s2.goal <> 'in_remission')
            ORDER BY sev_rank, s1.substance_name
            """,
            (pid,),
        )
        return cur.fetchall()


def check_anticholinergic_burden(pid: int) -> dict:
    """Sum the ACB score across the patient's active medications.

    Tiers:
      total >= 3 + (age >= 65 or 'dementia' in dx) -> MAJOR
      total >= 3                                   -> MOD
      total == 2                                   -> MIN
      total <= 1                                   -> (none)
    Returns dict with total, tier, and contributors list.
    """
    with cursor() as cur:
        cur.execute(
            """
            SELECT m.drug_name, dsf.severity, dsf.description,
                   (dsf.applies_when->>'acb_score')::int AS score
            FROM medications m
            JOIN drug_safety_flags dsf
              ON LOWER(dsf.drug_name) = LOWER(m.drug_name)
             AND dsf.flag_type = 'anticholinergic'
            WHERE m.patient_id = %s AND m.active
            ORDER BY score DESC, m.drug_name
            """,
            (pid,),
        )
        contributors = cur.fetchall()
        cur.execute(
            "SELECT age_group, primary_diagnosis FROM patients WHERE patient_id = %s",
            (pid,),
        )
        patient = cur.fetchone() or {}

    total = sum(c["score"] for c in contributors)
    age_low = _age_low(patient.get("age_group"))
    elderly = age_low is not None and age_low >= 65
    has_dementia = "dementia" in (patient.get("primary_diagnosis") or "").lower()

    if total <= 1:
        tier = None
    elif total == 2:
        tier = "minor"
    elif elderly or has_dementia:
        tier = "major"
    else:
        tier = "moderate"

    return {
        "total": total,
        "tier": tier,
        "contributors": contributors,
        "context": {
            "elderly": elderly,
            "dementia_in_dx": has_dementia,
            "age_low": age_low,
        },
    }


def _normalize_drug_lookup(name: str) -> str:
    """Lightweight normalization mirroring src.db.seed.normalize_drug for ad-hoc inputs."""
    n = name.strip().lower()
    return re.sub(r"\s+(er|xl|xr|sr|cr|ir|odt|dr|la|xt)$", "", n)


def evaluate_regimen(patient_id: int, candidate_drugs: list[str]) -> dict:
    """Simulate starting `candidate_drugs` on `patient_id` and return all safety findings.

    Re-runs drug-substance, intra-candidate drug-drug, candidate-vs-existing drug-drug,
    pregnancy, BEERS, lab-aware, plus initiation-specific cautions and baseline-lab
    requirements from drug_safety_flags.
    """
    candidates = [_normalize_drug_lookup(d) for d in candidate_drugs]

    with cursor() as cur:
        cur.execute(
            "SELECT age_group, sex, is_pregnant, planning_pregnancy, primary_diagnosis "
            "FROM patients WHERE patient_id = %s",
            (patient_id,),
        )
        patient = cur.fetchone()
        if not patient:
            return {"error": f"patient_id {patient_id} not found"}

        cur.execute(
            "SELECT LOWER(substance_name) AS s, substance_category "
            "FROM substance_use WHERE patient_id = %s",
            (patient_id,),
        )
        sub_rows = cur.fetchall()
        active_substances = {r["s"] for r in sub_rows}
        active_substance_categories = {r["substance_category"] for r in sub_rows if r["substance_category"]}

        cur.execute(
            "SELECT LOWER(drug_name) AS d FROM medications WHERE patient_id = %s AND active",
            (patient_id,),
        )
        existing_drugs = [r["d"] for r in cur.fetchall()]

        cur.execute("SELECT lab_name FROM lab_results WHERE patient_id = %s", (patient_id,))
        labs_on_file = {r["lab_name"] for r in cur.fetchall()}

    result: dict = {
        "patient_id": patient_id,
        "candidates": candidates,
        "drug_substance": [],
        "drug_drug_with_existing": [],
        "drug_drug_within_candidates": [],
        "pregnancy": [],
        "beers": [],
        "lab": [],
        "initiation_cautions": [],
        "baseline_labs_missing": [],
        "anticholinergic": None,
        "overall": "safe",
    }

    age_low = _age_low(patient["age_group"])
    age_eligible_beers = age_low is not None and age_low >= 65
    pregnant_or_planning = patient["is_pregnant"] or patient["planning_pregnancy"]
    primary_dx = (patient["primary_diagnosis"] or "").lower()

    with cursor() as cur:
        # Drug-substance: candidate x patient's substance_use
        if active_substances:
            cur.execute(
                """
                SELECT DISTINCT LOWER(ki.drug_name) AS drug, ki.substance_name,
                       ki.severity, ki.clinical_effect, ki.evidence_level
                FROM known_interactions ki
                WHERE LOWER(ki.drug_name) = ANY(%s)
                  AND LOWER(ki.substance_name) = ANY(%s)
                """,
                (candidates, list(active_substances)),
            )
            result["drug_substance"] = cur.fetchall()

        # Drug-drug: candidate x existing meds (using known_interactions both directions)
        if existing_drugs:
            cur.execute(
                """
                SELECT DISTINCT LOWER(ki.drug_name) AS a, LOWER(ki.substance_name) AS b,
                       ki.severity, ki.clinical_effect, ki.evidence_level
                FROM known_interactions ki
                WHERE (LOWER(ki.drug_name) = ANY(%s) AND LOWER(ki.substance_name) = ANY(%s))
                   OR (LOWER(ki.substance_name) = ANY(%s) AND LOWER(ki.drug_name) = ANY(%s))
                """,
                (candidates, existing_drugs, candidates, existing_drugs),
            )
            result["drug_drug_with_existing"] = cur.fetchall()

        # Drug-drug: candidate x other candidates
        if len(candidates) > 1:
            cur.execute(
                """
                SELECT DISTINCT LOWER(ki.drug_name) AS a, LOWER(ki.substance_name) AS b,
                       ki.severity, ki.clinical_effect, ki.evidence_level
                FROM known_interactions ki
                WHERE LOWER(ki.drug_name) = ANY(%s)
                  AND LOWER(ki.substance_name) = ANY(%s)
                """,
                (candidates, candidates),
            )
            result["drug_drug_within_candidates"] = cur.fetchall()

        # Single-drug safety flags: teratogen / BEERS / initiation_caution / baseline_required
        cur.execute(
            "SELECT LOWER(drug_name) AS drug, flag_type, severity, description, "
            "applies_when, evidence_level FROM drug_safety_flags "
            "WHERE LOWER(drug_name) = ANY(%s)",
            (candidates,),
        )
        flags = cur.fetchall()

    for f in flags:
        drug = f["drug"]
        ft = f["flag_type"]
        aw = f["applies_when"] or {}
        if ft == "teratogen" and pregnant_or_planning:
            result["pregnancy"].append({"drug": drug, "severity": f["severity"],
                                         "description": f["description"]})
        elif ft == "beers" and age_eligible_beers and (aw.get("min_age") or 0) <= age_low:
            result["beers"].append({"drug": drug, "severity": f["severity"],
                                     "description": f["description"]})
        elif ft == "initiation_caution":
            if _initiation_matches(aw, active_substance_categories, primary_dx, patient):
                result["initiation_cautions"].append({"drug": drug, "severity": f["severity"],
                                                       "description": f["description"]})
        elif ft == "baseline_required":
            needed = set(aw.get("baseline_labs", []))
            missing = sorted(needed - labs_on_file)
            if missing:
                result["baseline_labs_missing"].append({
                    "drug": drug, "severity": f["severity"],
                    "description": f["description"], "labs_missing": missing})

    # Anticholinergic burden as if candidates were added to existing meds
    existing_burden = check_anticholinergic_burden(patient_id)
    candidate_scores: list[dict] = []
    with cursor() as cur:
        cur.execute(
            """
            SELECT LOWER(drug_name) AS drug, description, severity,
                   (applies_when->>'acb_score')::int AS score
            FROM drug_safety_flags
            WHERE flag_type = 'anticholinergic' AND LOWER(drug_name) = ANY(%s)
            """,
            (candidates,),
        )
        candidate_scores = cur.fetchall()
    delta = sum(c["score"] for c in candidate_scores)
    projected_total = existing_burden["total"] + delta
    age_low = _age_low(patient.get("age_group"))
    elderly = age_low is not None and age_low >= 65
    has_dementia = "dementia" in (patient.get("primary_diagnosis") or "").lower()
    if projected_total <= 1:
        proj_tier = None
    elif projected_total == 2:
        proj_tier = "minor"
    elif elderly or has_dementia:
        proj_tier = "major"
    else:
        proj_tier = "moderate"
    result["anticholinergic"] = {
        "existing_total": existing_burden["total"],
        "candidate_delta": delta,
        "projected_total": projected_total,
        "projected_tier": proj_tier,
        "candidate_contributors": candidate_scores,
    }

    # Severity rollup
    sev_rank = {"major": 3, "moderate": 2, "minor": 1, "n/a": 0}
    worst = 0
    for bucket in ("drug_substance", "drug_drug_with_existing", "drug_drug_within_candidates",
                   "pregnancy", "beers", "initiation_cautions", "baseline_labs_missing"):
        for row in result[bucket]:
            worst = max(worst, sev_rank.get(row.get("severity", "n/a"), 0))
    if proj_tier:
        worst = max(worst, sev_rank.get(proj_tier, 0))
    result["overall"] = {3: "high_risk", 2: "caution", 1: "monitor", 0: "safe"}[worst]
    return result


def _initiation_matches(aw: dict, active_categories: set, primary_dx: str, patient: dict) -> bool:
    """Decide if an initiation_caution rule's applies_when matches the patient's state.
    Returns True only if every key in aw is satisfied (AND semantics)."""
    cat_filter = aw.get("active_substance_category")
    if cat_filter is not None:
        cats = {cat_filter} if isinstance(cat_filter, str) else set(cat_filter)
        if not (cats & active_categories):
            return False
    dx_filter = aw.get("diagnosis_contains")
    if dx_filter is not None:
        needles = [dx_filter] if isinstance(dx_filter, str) else list(dx_filter)
        if not any(n.lower() in primary_dx for n in needles):
            return False
    if "sex" in aw and (patient.get("sex") or "").upper() != aw["sex"].upper():
        return False
    if "age_min" in aw or "age_max" in aw:
        age = _age_low(patient.get("age_group"))
        if age is None:
            return False
        if "age_min" in aw and age < aw["age_min"]:
            return False
        if "age_max" in aw and age > aw["age_max"]:
            return False
    return True


def check_lab_concerns(pid: int) -> list[dict]:
    """Combine abnormal labs with active medications to surface clinically actionable alerts.

    Rules:
      - AST or ALT critical_high (>3xULN) -> MAJOR generic hepatic alert.
      - AST or ALT high + active hepatotoxic med -> MAJOR med-specific hep alert.
      - K low or critical_low + active QT-prolonging med -> MAJOR torsades risk.
      - CIWA >= 10 (moderate alcohol withdrawal) + active bupropion / tramadol
        (seizure-threshold lowering) -> MAJOR withdrawal-seizure alert.
      - Elevated lithium_level -> MAJOR lithium toxicity alert if patient on lithium.
    """
    with cursor() as cur:
        cur.execute(
            "SELECT lab_name, value, unit, uln, lln, abnormal_flag "
            "FROM lab_results WHERE patient_id = %s ORDER BY lab_id",
            (pid,),
        )
        labs = cur.fetchall()
        cur.execute(
            "SELECT LOWER(drug_name) AS drug FROM medications "
            "WHERE patient_id = %s AND active",
            (pid,),
        )
        drugs = {r["drug"] for r in cur.fetchall()}
        cur.execute(
            "SELECT LOWER(drug_name) AS drug, flag_type, severity, description "
            "FROM drug_safety_flags WHERE flag_type IN ('hepatotox', 'qt', 'seizure_threshold')",
        )
        flag_lookup = {}
        for r in cur.fetchall():
            flag_lookup.setdefault(r["flag_type"], {})[r["drug"]] = r

    alerts: list[dict] = []

    def add(severity: str, message: str, evidence: str = "A"):
        alerts.append({"severity": severity, "message": message, "evidence": evidence})

    hep_drugs_active = drugs & flag_lookup.get("hepatotox", {}).keys()
    qt_drugs_active = drugs & flag_lookup.get("qt", {}).keys()
    sz_drugs_active = drugs & flag_lookup.get("seizure_threshold", {}).keys()

    for lab in labs:
        name = lab["lab_name"]
        flag = lab["abnormal_flag"]
        val = lab["value"]

        if name in ("AST", "ALT") and flag == "critical_high":
            add("major", f"{name} {val} (>3x ULN): acute hepatic injury — review all "
                        f"hepatically-cleared meds; consider dose reduction or hold")
            if hep_drugs_active:
                add("major", f"Active hepatotoxic med(s) {sorted(hep_drugs_active)} "
                            f"with {name} {val}: STOP/HOLD candidates")
        elif name in ("AST", "ALT") and flag == "high":
            if hep_drugs_active:
                add("major", f"{name} {val} elevated with active hepatotoxic med(s) "
                            f"{sorted(hep_drugs_active)}: closely monitor / consider hold")

        if name == "K" and flag in ("low", "critical_low") and qt_drugs_active:
            add("major", f"K {val} {flag} with QT-prolonging med(s) {sorted(qt_drugs_active)}: "
                        f"torsades risk — repleat K, recheck ECG")

        if name == "MG" and flag in ("low", "critical_low") and qt_drugs_active:
            add("major", f"Mg {val} {flag} with QT-prolonging med(s) {sorted(qt_drugs_active)}: "
                        f"torsades risk — repleat Mg")

        if name == "CIWA" and val >= 10:
            # Driven by the seizure_threshold flags in drug_safety_flags (sz_drugs_active),
            # not a hardcoded pair. The literal {"bupropion", "tramadol"} that used to be
            # here happened to match the knowledge base exactly, so any seizure-threshold
            # drug added later (clozapine, maprotiline, meperidine) would have been flagged
            # in the database and silently ignored here.
            if sz_drugs_active:
                sz_meds = sz_drugs_active
                add("major", f"CIWA {val} (active alcohol withdrawal) on seizure-threshold-"
                            f"lowering med(s) {sorted(sz_meds)}: HOLD med — high risk of "
                            f"withdrawal seizure")
            else:
                add("moderate", f"CIWA {val} suggests moderate-severe alcohol withdrawal; "
                                f"consider benzodiazepine protocol")

        if name == "LITHIUM_LEVEL" and flag in ("high", "critical_high"):
            if "lithium" in drugs:
                add("major" if flag == "critical_high" else "moderate",
                    f"Lithium level {val} {flag}: toxicity risk — hold lithium, "
                    f"recheck level, hydrate")

    return alerts


def check_beers(pid: int) -> list[dict]:
    """Surface BEERS-elderly flags when the patient's age >= the rule's min_age."""
    with cursor() as cur:
        cur.execute("SELECT age_group FROM patients WHERE patient_id = %s", (pid,))
        row = cur.fetchone()
        age = _age_low(row["age_group"]) if row else None
        if age is None or age < 65:
            return []
        cur.execute(
            """
            SELECT m.drug_name, dsf.severity, dsf.description, dsf.evidence_level,
                   (dsf.applies_when->>'min_age')::int AS min_age
            FROM medications m
            JOIN drug_safety_flags dsf
              ON LOWER(dsf.drug_name) = LOWER(m.drug_name)
             AND dsf.flag_type = 'beers'
             AND (dsf.applies_when->>'min_age')::int <= %s
            WHERE m.patient_id = %s AND m.active
            ORDER BY
              CASE dsf.severity
                WHEN 'major' THEN 1 WHEN 'moderate' THEN 2 WHEN 'minor' THEN 3 ELSE 4
              END
            """,
            (age, pid),
        )
        return cur.fetchall()


def check_emerging(pid: int) -> list[dict]:
    with cursor() as cur:
        cur.execute(
            """
            SELECT DISTINCT m.drug_name, ns.substance_name AS novel_substance,
                   ei.suspected_effect, ei.confidence_level
            FROM medications m
            JOIN substance_use s ON s.patient_id = m.patient_id
            JOIN novel_substances ns ON LOWER(ns.substance_name) = LOWER(s.substance_name)
            JOIN emerging_interactions ei
              ON ei.novel_substance_id = ns.novel_id
             AND LOWER(ei.drug_name) = LOWER(m.drug_name)
            WHERE m.patient_id = %s AND m.active
              AND ei.promoted_to_known = FALSE
            ORDER BY m.drug_name
            """,
            (pid,),
        )
        return cur.fetchall()


def emerging_via_substance(pid: int) -> list[dict]:
    """Surface phenibut↔street-substance candidates when phenibut is a substance the patient uses
    AND a co-substance the patient uses matches an emerging interaction 'drug_name' slot."""
    with cursor() as cur:
        cur.execute(
            """
            SELECT s2.substance_name AS co_substance, ns.substance_name AS novel_substance,
                   ei.suspected_effect, ei.confidence_level
            FROM substance_use s_novel
            JOIN novel_substances ns ON LOWER(ns.substance_name) = LOWER(s_novel.substance_name)
            JOIN emerging_interactions ei ON ei.novel_substance_id = ns.novel_id
            JOIN substance_use s2 ON s2.patient_id = s_novel.patient_id
              AND LOWER(s2.substance_name) = LOWER(ei.drug_name)
            WHERE s_novel.patient_id = %s
              AND s_novel.is_novel_substance = TRUE
            """,
            (pid,),
        )
        return cur.fetchall()


# ---------------------------------------------------------------------
# Report formatting
# ---------------------------------------------------------------------

SEV_ICON = {"major": "[MAJOR]", "moderate": "[MOD]", "minor": "[MIN]"}


def format_patient(p: dict) -> str:
    out = []
    case = p["first_name"].replace("Case_", "")
    out.append(f"\n{'=' * 78}")
    out.append(f"CASE {case} | {p['age_group']} | {p['sex']}")
    out.append(f"Dx: {p['primary_diagnosis']}")
    out.append("=" * 78)
    pid = p["patient_id"]

    meds = fetch_meds(pid)
    subs = fetch_substances(pid)
    out.append(f"\nMedications ({len(meds)}):")
    for m in meds:
        dose = m["dose"] or ""
        freq = m["frequency"] or ""
        out.append(f"  - {m['drug_name']} {dose} {freq}".rstrip())
    out.append(f"\nSubstances ({len(subs)}):")
    for s in subs:
        novel = " [NOVEL]" if s["is_novel_substance"] else ""
        out.append(f"  - {s['substance_name']} ({s['substance_category']}){novel}: {s['frequency']}")

    out.append("\n--- Clinician-documented concerns ---")
    for c in fetch_concerns(pid):
        out.append(f"  > {c[:120]}")
    out.append("\n--- Clinician actions ---")
    for a in fetch_actions(pid):
        out.append(f"  > {a[:120]}")

    out.append("\n--- SYSTEM-FLAGGED drug-substance interactions ---")
    ds = check_drug_substance(pid)
    if not ds:
        out.append("  (none)")
    for r in ds:
        icon = SEV_ICON.get(r["severity"], "")
        out.append(f"  {icon} {r['drug_name']} <-> {r['substance_name']} "
                   f"(evidence {r['evidence_level']}): {r['clinical_effect']}")

    out.append("\n--- SYSTEM-FLAGGED drug-drug interactions ---")
    dd = check_drug_drug(pid)
    if not dd:
        out.append("  (none)")
    for r in dd:
        icon = SEV_ICON.get(r["severity"], "")
        out.append(f"  {icon} {r['drug_a']} <-> {r['drug_b']}: {r['clinical_effect']}")

    out.append("\n--- SYSTEM-FLAGGED substance-substance interactions ---")
    ss = check_substance_substance(pid)
    if not ss:
        out.append("  (none)")
    for r in ss:
        icon = SEV_ICON.get(r["severity"], "")
        out.append(f"  {icon} {r['sub_a']} <-> {r['sub_b']} (evidence "
                   f"{r['evidence_level']}): {r['clinical_effect']}")

    out.append("\n--- SYSTEM-FLAGGED emerging-substance interactions ---")
    em = check_emerging(pid) + emerging_via_substance(pid)
    if not em:
        out.append("  (none)")
    for r in em:
        partner = r.get("drug_name") or r.get("co_substance")
        out.append(f"  [EMERGING/{r['confidence_level']}] {partner} <-> "
                   f"{r['novel_substance']}: {r['suspected_effect']}")

    out.append("\n--- SYSTEM-FLAGGED pregnancy / teratogen concerns ---")
    pr = check_pregnancy_risks(pid)
    if not pr:
        out.append("  (n/a or none)")
    for r in pr:
        icon = SEV_ICON.get(r["severity"], "")
        out.append(f"  {icon} {r['drug_name']} (evidence {r['evidence_level']}): "
                   f"{r['description'][:140]}")

    out.append("\n--- SYSTEM-FLAGGED BEERS-elderly concerns ---")
    br = check_beers(pid)
    if not br:
        out.append("  (n/a or none)")
    for r in br:
        icon = SEV_ICON.get(r["severity"], "")
        out.append(f"  {icon} {r['drug_name']} (BEERS, evidence {r['evidence_level']}): "
                   f"{r['description'][:140]}")

    out.append("\n--- SYSTEM-FLAGGED lab-based alerts ---")
    lab_alerts = check_lab_concerns(pid)
    if not lab_alerts:
        out.append("  (n/a or none)")
    for r in lab_alerts:
        icon = SEV_ICON.get(r["severity"], "")
        out.append(f"  {icon} {r['message']}")

    out.append("\n--- SYSTEM-FLAGGED anticholinergic burden (ACB) ---")
    acb = check_anticholinergic_burden(pid)
    if acb["tier"] is None:
        out.append(f"  ACB total = {acb['total']} (no alert)")
    else:
        icon = SEV_ICON.get(acb["tier"], "")
        ctx = []
        if acb["context"]["elderly"]:
            ctx.append("elderly")
        if acb["context"]["dementia_in_dx"]:
            ctx.append("dementia")
        ctx_str = f" [{'+'.join(ctx)}]" if ctx else ""
        out.append(f"  {icon} ACB total = {acb['total']}{ctx_str}")
        for c in acb["contributors"]:
            out.append(f"      +{c['score']}  {c['drug_name']}: {c['description'][:90]}")

    return "\n".join(out)


def summary_table(patients: list[dict]) -> str:
    lines = []
    lines.append("\n" + "=" * 78)
    lines.append("SUMMARY")
    lines.append("=" * 78)
    lines.append(f"{'Case':<5} {'Meds':<5} {'Subs':<5} {'D-S':<5} {'D-D':<5} {'S-S':<5} "
                 f"{'Emerg':<6} {'Preg':<5} {'BEERS':<6} {'Labs':<5} {'ACB':<11} "
                 f"{'Concerns':<9} {'Actions':<8}")
    lines.append("-" * 98)
    totals = {"ds": 0, "dd": 0, "ss": 0, "em": 0, "pr": 0, "br": 0, "lab": 0,
              "acb_alerts": 0, "concerns": 0, "actions": 0}
    for p in patients:
        pid = p["patient_id"]
        case = p["first_name"].replace("Case_", "")
        ds = len(check_drug_substance(pid))
        dd = len(check_drug_drug(pid))
        ss = len(check_substance_substance(pid))
        em = len(check_emerging(pid)) + len(emerging_via_substance(pid))
        pr = len(check_pregnancy_risks(pid))
        br = len(check_beers(pid))
        lab = len(check_lab_concerns(pid))
        acb = check_anticholinergic_burden(pid)
        acb_str = f"{acb['total']}({acb['tier'][:3]})" if acb["tier"] else f"{acb['total']}"
        concerns = len(fetch_concerns(pid))
        actions = len(fetch_actions(pid))
        meds = len(fetch_meds(pid))
        subs = len(fetch_substances(pid))
        lines.append(f"{case:<5} {meds:<5} {subs:<5} {ds:<5} {dd:<5} {ss:<5} "
                     f"{em:<6} {pr:<5} {br:<6} {lab:<5} {acb_str:<11} "
                     f"{concerns:<9} {actions:<8}")
        if acb["tier"]:
            totals["acb_alerts"] += 1
        for k, v in (("ds", ds), ("dd", dd), ("ss", ss), ("em", em), ("pr", pr),
                     ("br", br), ("lab", lab), ("concerns", concerns), ("actions", actions)):
            totals[k] += v
    lines.append("-" * 98)
    lines.append(f"Totals: {totals['ds']} D-S, {totals['dd']} D-D, {totals['ss']} S-S, "
                 f"{totals['em']} emerging, {totals['pr']} pregnancy, "
                 f"{totals['br']} BEERS, {totals['lab']} lab, "
                 f"{totals['acb_alerts']} ACB; "
                 f"{totals['concerns']} concerns, {totals['actions']} actions")
    return "\n".join(lines)


def main():
    patients = fetch_patients()
    for p in patients:
        print(format_patient(p))
    print(summary_table(patients))


if __name__ == "__main__":
    main()
