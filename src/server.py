"""PRISM MCP server — registers the 21 existing clinical tools.

Tools 22-35 (FAERS, emerging substance, population risk) will be added
in subsequent phases. Implementations here are minimal scaffolds that
read/write the database; richer logic (NSDUH risk tier computation,
MedDRA mapping, intervention generation) is filled in by later modules.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from fastmcp import FastMCP

from src.db.connection import cursor

mcp = FastMCP("prism")


def _to_jsonable(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    out = {}
    for k, v in row.items():
        if isinstance(v, date):
            out[k] = v.isoformat()
        else:
            out[k] = v
    return out


# -------------------------------------------------------------------
# Tool 1: create_patient_profile
# -------------------------------------------------------------------
@mcp.tool
def create_patient_profile(
    first_name: str,
    last_name: str,
    date_of_birth: str,
    sex: str,
    race_ethnicity: str | None = None,
    age_group: str | None = None,
    insurance_type: str | None = None,
    primary_diagnosis: str | None = None,
) -> dict[str, Any]:
    """Create a new patient profile with demographics."""
    with cursor(commit=True) as cur:
        cur.execute(
            """
            INSERT INTO patients (first_name, last_name, date_of_birth, sex,
                race_ethnicity, age_group, insurance_type, primary_diagnosis)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING patient_id
            """,
            (first_name, last_name, date_of_birth, sex, race_ethnicity,
             age_group, insurance_type, primary_diagnosis),
        )
        return {"patient_id": cur.fetchone()["patient_id"]}


# -------------------------------------------------------------------
# Tool 2: get_patient_profile
# -------------------------------------------------------------------
@mcp.tool
def get_patient_profile(patient_id: int) -> dict[str, Any] | None:
    """Return full patient profile including risk tier."""
    with cursor() as cur:
        cur.execute("SELECT * FROM patients WHERE patient_id = %s", (patient_id,))
        return _to_jsonable(cur.fetchone())


# -------------------------------------------------------------------
# Tool 3: add_medication
# -------------------------------------------------------------------
@mcp.tool
def add_medication(
    patient_id: int,
    drug_name: str,
    generic_name: str | None = None,
    rxnorm_code: str | None = None,
    dose: str | None = None,
    route: str | None = None,
    frequency: str | None = None,
    prescriber: str | None = None,
    start_date: str | None = None,
) -> dict[str, Any]:
    """Add a prescribed medication for a patient (RxNorm lookup pluggable)."""
    with cursor(commit=True) as cur:
        cur.execute(
            """
            INSERT INTO medications (patient_id, drug_name, generic_name,
                rxnorm_code, dose, route, frequency, prescriber, start_date)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING medication_id
            """,
            (patient_id, drug_name, generic_name, rxnorm_code, dose, route,
             frequency, prescriber, start_date),
        )
        return {"medication_id": cur.fetchone()["medication_id"]}


# -------------------------------------------------------------------
# Tool 4: get_medications
# -------------------------------------------------------------------
@mcp.tool
def get_medications(patient_id: int, active_only: bool = True) -> list[dict[str, Any]]:
    """List medications for a patient."""
    with cursor() as cur:
        if active_only:
            cur.execute(
                "SELECT * FROM medications WHERE patient_id = %s AND active = TRUE",
                (patient_id,),
            )
        else:
            cur.execute("SELECT * FROM medications WHERE patient_id = %s", (patient_id,))
        return [_to_jsonable(r) for r in cur.fetchall()]


# -------------------------------------------------------------------
# Tool 5: add_substance
# -------------------------------------------------------------------
@mcp.tool
def add_substance(
    patient_id: int,
    substance_name: str,
    substance_category: str | None = None,
    frequency: str | None = None,
    route_of_use: str | None = None,
    goal: str | None = None,
    last_use_date: str | None = None,
    is_novel_substance: bool = False,
    novel_substance_source: str | None = None,
) -> dict[str, Any]:
    """Track substance use, including novel substances flagged from surveillance pipelines."""
    with cursor(commit=True) as cur:
        cur.execute(
            """
            INSERT INTO substance_use (patient_id, substance_name, substance_category,
                frequency, route_of_use, goal, last_use_date, is_novel_substance,
                novel_substance_source)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING substance_id
            """,
            (patient_id, substance_name, substance_category, frequency, route_of_use,
             goal, last_use_date, is_novel_substance, novel_substance_source),
        )
        return {"substance_id": cur.fetchone()["substance_id"]}


# -------------------------------------------------------------------
# Tool 6: get_substances
# -------------------------------------------------------------------
@mcp.tool
def get_substances(patient_id: int) -> list[dict[str, Any]]:
    """List tracked substances for a patient."""
    with cursor() as cur:
        cur.execute("SELECT * FROM substance_use WHERE patient_id = %s", (patient_id,))
        return [_to_jsonable(r) for r in cur.fetchall()]


# -------------------------------------------------------------------
# Tool 7: check_drug_drug_interactions
# -------------------------------------------------------------------
@mcp.tool
def check_drug_drug_interactions(patient_id: int) -> list[dict[str, Any]]:
    """Standard drug-drug interaction check across the patient's active medications."""
    with cursor() as cur:
        cur.execute(
            """
            SELECT m1.drug_name AS drug_a, m2.drug_name AS drug_b, ki.*
            FROM medications m1
            JOIN medications m2 ON m1.patient_id = m2.patient_id AND m1.medication_id < m2.medication_id
            JOIN known_interactions ki
              ON (LOWER(ki.drug_name) = LOWER(m1.drug_name) AND LOWER(ki.substance_name) = LOWER(m2.drug_name))
              OR (LOWER(ki.drug_name) = LOWER(m2.drug_name) AND LOWER(ki.substance_name) = LOWER(m1.drug_name))
            WHERE m1.patient_id = %s AND m1.active AND m2.active
            """,
            (patient_id,),
        )
        return [_to_jsonable(r) for r in cur.fetchall()]


# -------------------------------------------------------------------
# Tool 8: check_drug_substance_interactions
# -------------------------------------------------------------------
@mcp.tool
def check_drug_substance_interactions(patient_id: int) -> list[dict[str, Any]]:
    """Check known interactions between the patient's medications and tracked substances."""
    with cursor() as cur:
        cur.execute(
            """
            SELECT m.drug_name, s.substance_name, ki.*
            FROM medications m
            JOIN substance_use s ON s.patient_id = m.patient_id
            JOIN known_interactions ki
              ON LOWER(ki.drug_name) = LOWER(m.drug_name)
             AND LOWER(ki.substance_name) = LOWER(s.substance_name)
            WHERE m.patient_id = %s AND m.active
            """,
            (patient_id,),
        )
        return [_to_jsonable(r) for r in cur.fetchall()]


# -------------------------------------------------------------------
# Tool 9: check_emerging_interactions
# -------------------------------------------------------------------
@mcp.tool
def check_emerging_interactions(patient_id: int) -> list[dict[str, Any]]:
    """Check candidate interactions involving novel substances for a patient."""
    with cursor() as cur:
        cur.execute(
            """
            SELECT m.drug_name, ns.substance_name AS novel_substance, ei.*
            FROM medications m
            JOIN substance_use s ON s.patient_id = m.patient_id
            JOIN novel_substances ns ON LOWER(ns.substance_name) = LOWER(s.substance_name)
            JOIN emerging_interactions ei
              ON ei.novel_substance_id = ns.novel_id
             AND LOWER(ei.drug_name) = LOWER(m.drug_name)
            WHERE m.patient_id = %s AND m.active AND ei.promoted_to_known = FALSE
            """,
            (patient_id,),
        )
        return [_to_jsonable(r) for r in cur.fetchall()]


# -------------------------------------------------------------------
# Tool 10: run_comprehensive_interaction_check
# -------------------------------------------------------------------
@mcp.tool
def run_comprehensive_interaction_check(patient_id: int) -> dict[str, Any]:
    """All three interaction checks (drug-drug, substance-drug, substance-substance)
    via the 7-level cascade + compound-risk synthesis + auto-screening queue."""
    from src.cascade_tools import comprehensive_check
    return comprehensive_check(patient_id)


# -------------------------------------------------------------------
# Tool 11: run_audit_screening
# -------------------------------------------------------------------
AUDIT_MAX = 40


@mcp.tool
def run_audit_screening(patient_id: int, responses: list[int]) -> dict[str, Any]:
    """AUDIT alcohol screening. `responses` is a list of 10 integers (0-4)."""
    score = sum(responses)
    if score < 8:
        interp = "Low risk"
    elif score < 16:
        interp = "Hazardous drinking"
    elif score < 20:
        interp = "Harmful drinking"
    else:
        interp = "Alcohol dependence likely"
    with cursor(commit=True) as cur:
        cur.execute(
            """
            INSERT INTO screening_results (patient_id, screening_type, total_score,
                max_score, interpretation, responses)
            VALUES (%s, 'AUDIT', %s, %s, %s, %s::jsonb)
            RETURNING screening_id
            """,
            (patient_id, score, AUDIT_MAX, interp, json.dumps(responses)),
        )
        return {"screening_id": cur.fetchone()["screening_id"], "score": score,
                "interpretation": interp}


# -------------------------------------------------------------------
# Tool 12: run_dast_screening
# -------------------------------------------------------------------
DAST_MAX = 10


@mcp.tool
def run_dast_screening(patient_id: int, responses: list[int]) -> dict[str, Any]:
    """DAST-10 drug screening. `responses` is a list of 10 yes/no answers (0 or 1)."""
    score = sum(responses)
    if score == 0:
        interp = "No problems reported"
    elif score < 3:
        interp = "Low level"
    elif score < 6:
        interp = "Moderate level"
    elif score < 9:
        interp = "Substantial level"
    else:
        interp = "Severe level"
    with cursor(commit=True) as cur:
        cur.execute(
            """
            INSERT INTO screening_results (patient_id, screening_type, total_score,
                max_score, interpretation, responses)
            VALUES (%s, 'DAST-10', %s, %s, %s, %s::jsonb)
            RETURNING screening_id
            """,
            (patient_id, score, DAST_MAX, interp, json.dumps(responses)),
        )
        return {"screening_id": cur.fetchone()["screening_id"], "score": score,
                "interpretation": interp}


# -------------------------------------------------------------------
# Tool 13: record_adverse_event
# -------------------------------------------------------------------
@mcp.tool
def record_adverse_event(
    patient_id: int,
    event_description: str,
    meddra_pt_code: str | None = None,
    meddra_pt_name: str | None = None,
    meddra_soc: str | None = None,
    severity: str | None = None,
    onset_date: str | None = None,
    medications_at_time: list[str] | None = None,
    substances_at_time: list[str] | None = None,
    outcome: str | None = None,
    reporter_type: str | None = None,
) -> dict[str, Any]:
    """Document an adverse event with MedDRA coding."""
    with cursor(commit=True) as cur:
        cur.execute(
            """
            INSERT INTO adverse_events (patient_id, event_description, meddra_pt_code,
                meddra_pt_name, meddra_soc, severity, onset_date, medications_at_time,
                substances_at_time, outcome, reporter_type)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING event_id
            """,
            (patient_id, event_description, meddra_pt_code, meddra_pt_name, meddra_soc,
             severity, onset_date, medications_at_time or [], substances_at_time or [],
             outcome, reporter_type),
        )
        return {"event_id": cur.fetchone()["event_id"]}


# -------------------------------------------------------------------
# Tool 14: map_to_meddra
# -------------------------------------------------------------------
@mcp.tool
def map_to_meddra(symptom_description: str) -> dict[str, Any]:
    """Map free-text symptom to MedDRA preferred term. Stub — real impl wires to MedDRA service."""
    return {"input": symptom_description, "meddra_pt_code": None,
            "meddra_pt_name": None, "note": "MedDRA mapping service not yet wired"}


# -------------------------------------------------------------------
# Tool 15: generate_fda_report
# -------------------------------------------------------------------
@mcp.tool
def generate_fda_report(event_id: int) -> dict[str, Any]:
    """Generate an FDA-compatible ICSR for a recorded adverse event."""
    with cursor(commit=True) as cur:
        cur.execute("SELECT * FROM adverse_events WHERE event_id = %s", (event_id,))
        event = cur.fetchone()
        if not event:
            return {"error": f"event_id {event_id} not found"}
        cur.execute(
            "UPDATE adverse_events SET fda_report_generated = TRUE WHERE event_id = %s",
            (event_id,),
        )
        return {"event_id": event_id, "icsr": _to_jsonable(event),
                "status": "draft_generated"}


# -------------------------------------------------------------------
# Tool 16: get_risk_tier
# -------------------------------------------------------------------
@mcp.tool
def get_risk_tier(patient_id: int) -> dict[str, Any]:
    """Compute patient risk tier from NSDUH-derived population profiles."""
    with cursor() as cur:
        cur.execute(
            """
            SELECT p.age_group, p.risk_tier,
                   array_agg(DISTINCT s.substance_category) AS substance_categories
            FROM patients p
            LEFT JOIN substance_use s ON s.patient_id = p.patient_id
            WHERE p.patient_id = %s
            GROUP BY p.age_group, p.risk_tier
            """,
            (patient_id,),
        )
        row = cur.fetchone()
        if not row:
            return {"error": "patient not found"}
        cur.execute(
            """
            SELECT MAX(predicted_probability) AS max_pp
            FROM nsduh_risk_profiles
            WHERE age_group = %s AND substance_type = ANY(%s)
            """,
            (row["age_group"], row["substance_categories"] or []),
        )
        pp = cur.fetchone()["max_pp"]
        tier = row["risk_tier"]
        if pp is not None:
            tier = "high" if pp >= 0.5 else "moderate" if pp >= 0.2 else "low"
        return {"patient_id": patient_id, "risk_tier": tier,
                "max_predicted_probability": float(pp) if pp is not None else None}


# -------------------------------------------------------------------
# Tool 17: generate_intervention
# -------------------------------------------------------------------
@mcp.tool
def generate_intervention(patient_id: int, trigger_source: str,
                          recommendation: str) -> dict[str, Any]:
    """Record an intervention recommendation (real impl calls Claude for outreach draft)."""
    with cursor(commit=True) as cur:
        cur.execute(
            """
            INSERT INTO clinical_interventions (patient_id, intervention_type,
                trigger_source, recommendation)
            VALUES (%s, 'recommendation', %s, %s)
            RETURNING intervention_id
            """,
            (patient_id, trigger_source, recommendation),
        )
        return {"intervention_id": cur.fetchone()["intervention_id"]}


# -------------------------------------------------------------------
# Tool 18: draft_provider_alert
# -------------------------------------------------------------------
@mcp.tool
def draft_provider_alert(patient_id: int, drug_name: str,
                         substance_name: str, severity: str) -> dict[str, Any]:
    """Draft an alert message for the prescriber."""
    draft = (f"ALERT ({severity.upper()}): Patient {patient_id} taking {drug_name} "
             f"has documented use of {substance_name}. Consider reviewing the "
             f"interaction evidence and contacting the prescriber.")
    return {"patient_id": patient_id, "draft": draft}


# -------------------------------------------------------------------
# Tool 19: get_patient_timeline
# -------------------------------------------------------------------
@mcp.tool
def get_patient_timeline(patient_id: int) -> list[dict[str, Any]]:
    """Chronological merged view of meds, substances, screenings, adverse events."""
    timeline = []
    with cursor() as cur:
        cur.execute(
            """
            SELECT 'medication' AS kind, start_date AS event_date, drug_name AS detail
            FROM medications WHERE patient_id = %s AND start_date IS NOT NULL
            UNION ALL
            SELECT 'substance' AS kind, last_use_date AS event_date, substance_name AS detail
            FROM substance_use WHERE patient_id = %s AND last_use_date IS NOT NULL
            UNION ALL
            SELECT 'screening' AS kind, administered_date::date AS event_date,
                   screening_type || ' (score ' || total_score || ')' AS detail
            FROM screening_results WHERE patient_id = %s
            UNION ALL
            SELECT 'adverse_event' AS kind, onset_date AS event_date, event_description AS detail
            FROM adverse_events WHERE patient_id = %s AND onset_date IS NOT NULL
            ORDER BY event_date
            """,
            (patient_id, patient_id, patient_id, patient_id),
        )
        for r in cur.fetchall():
            timeline.append(_to_jsonable(r))
    return timeline


# -------------------------------------------------------------------
# Tool 20: update_substance_goal
# -------------------------------------------------------------------
@mcp.tool
def update_substance_goal(substance_id: int, goal: str) -> dict[str, Any]:
    """Update the treatment goal for a tracked substance (abstinence, reduction, monitoring)."""
    with cursor(commit=True) as cur:
        cur.execute(
            "UPDATE substance_use SET goal = %s WHERE substance_id = %s RETURNING substance_id",
            (goal, substance_id),
        )
        row = cur.fetchone()
        if not row:
            return {"error": f"substance_id {substance_id} not found"}
        return {"substance_id": row["substance_id"], "goal": goal}


# -------------------------------------------------------------------
# Tool 21: get_interaction_evidence
# -------------------------------------------------------------------
@mcp.tool
def get_interaction_evidence(interaction_id: int) -> list[dict[str, Any]]:
    """Show full evidence trail for a known interaction."""
    with cursor() as cur:
        cur.execute(
            "SELECT * FROM evidence_trail WHERE interaction_id = %s ORDER BY date_added",
            (interaction_id,),
        )
        return [_to_jsonable(r) for r in cur.fetchall()]


# -------------------------------------------------------------------
# Tool 22: evaluate_regimen (initiation-safety simulator)
# -------------------------------------------------------------------
@mcp.tool
def evaluate_regimen(patient_id: int, candidate_drugs: list[str]) -> dict[str, Any]:
    """Simulate adding one or more candidate medications to a patient's regimen.

    Re-runs every safety layer against the candidates: drug-substance,
    drug-drug (vs existing meds and within candidates), pregnancy/teratogen,
    BEERS-elderly, plus initiation-specific cautions (e.g., stimulant Rx in
    active stimulant use disorder) and baseline-lab requirements
    (e.g., TSH/Cr before lithium).
    """
    from src.db.validate import evaluate_regimen as _eval
    return _eval(patient_id, candidate_drugs)


# -------------------------------------------------------------------
# Path 3: register the 7-level-cascade tools (tools 23+)
#   check_substance_substance_interactions, check_drug_drug_interactions_cascade,
#   check_substance_drug_interactions_cascade, run_comprehensive_interaction_check,
#   compare_medication_options, get_cascade_summary, query_faers_signals,
#   get_nsduh_risk_profile, run_gad7_screening, run_phq9_screening, run_beers_check
# -------------------------------------------------------------------
from src.cascade_tools import register_cascade_tools  # noqa: E402
from src.extra_tools import register_extra_tools  # noqa: E402

register_cascade_tools(mcp)
register_extra_tools(mcp)


if __name__ == "__main__":
    import sys
    if "--http" in sys.argv:
        mcp.run(transport="http", host="127.0.0.1", port=8000)
    else:
        mcp.run()
