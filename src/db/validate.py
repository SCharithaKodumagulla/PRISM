"""Run comprehensive interaction checks across all loaded patients
and produce a comparison report against documented clinician concerns.

Usage:
    python -m src.db.validate
"""

from __future__ import annotations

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
            if "bupropion" in drugs or "tramadol" in drugs:
                sz_meds = drugs & {"bupropion", "tramadol"}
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

    return "\n".join(out)


def summary_table(patients: list[dict]) -> str:
    lines = []
    lines.append("\n" + "=" * 78)
    lines.append("SUMMARY")
    lines.append("=" * 78)
    lines.append(f"{'Case':<5} {'Meds':<5} {'Subs':<5} {'D-S':<5} {'D-D':<5} {'Emerg':<6} "
                 f"{'Preg':<5} {'BEERS':<6} {'Labs':<5} {'Concerns':<9} {'Actions':<8}")
    lines.append("-" * 80)
    totals = {"ds": 0, "dd": 0, "em": 0, "pr": 0, "br": 0, "lab": 0,
              "concerns": 0, "actions": 0}
    for p in patients:
        pid = p["patient_id"]
        case = p["first_name"].replace("Case_", "")
        ds = len(check_drug_substance(pid))
        dd = len(check_drug_drug(pid))
        em = len(check_emerging(pid)) + len(emerging_via_substance(pid))
        pr = len(check_pregnancy_risks(pid))
        br = len(check_beers(pid))
        lab = len(check_lab_concerns(pid))
        concerns = len(fetch_concerns(pid))
        actions = len(fetch_actions(pid))
        meds = len(fetch_meds(pid))
        subs = len(fetch_substances(pid))
        lines.append(f"{case:<5} {meds:<5} {subs:<5} {ds:<5} {dd:<5} {em:<6} "
                     f"{pr:<5} {br:<6} {lab:<5} {concerns:<9} {actions:<8}")
        for k, v in (("ds", ds), ("dd", dd), ("em", em), ("pr", pr), ("br", br),
                     ("lab", lab), ("concerns", concerns), ("actions", actions)):
            totals[k] += v
    lines.append("-" * 80)
    lines.append(f"Totals: {totals['ds']} D-S, {totals['dd']} D-D, "
                 f"{totals['em']} emerging, {totals['pr']} pregnancy, "
                 f"{totals['br']} BEERS, {totals['lab']} lab; "
                 f"{totals['concerns']} concerns, {totals['actions']} actions")
    return "\n".join(lines)


def main():
    patients = fetch_patients()
    for p in patients:
        print(format_patient(p))
    print(summary_table(patients))


if __name__ == "__main__":
    main()
