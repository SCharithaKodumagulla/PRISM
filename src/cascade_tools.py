"""Path 3 cascade-backed MCP tools (wires CascadeEngine to the database).

register_cascade_tools(mcp) adds the new interaction/screening/population tools that
upgrade PRISM toward the 42-tool registry. Each interaction check runs the 7-level
cascade; L6 is backed by the imported FAERS signals and L1/L7 are supplemented by the
known_interactions table. Results are persisted to the cascade audit tables.

The tools surface evidence only -- they never prescribe or advise.
"""
from __future__ import annotations
import json
from typing import Any

from src.db.connection import cursor
from src.cascade import CascadeEngine, SEV_RANK


# ---- DB-backed cascade evidence lookups -----------------------------------
def _faers_lookup(a: str, b: str):
    """L6: is either agent implicated in a FAERS signal? (drug-level)."""
    with cursor() as cur:
        cur.execute(
            """SELECT drug_name, adverse_event, ror, case_count, evidence_level
               FROM faers_signals
               WHERE lower(drug_name) IN (%s, %s) AND signal_meets_criteria = TRUE
               ORDER BY ror DESC LIMIT 1""",
            (a.lower(), b.lower()))
        r = cur.fetchone()
    if not r:
        return None
    sev = "major" if (r["ror"] or 0) > 5 else "moderate"
    return {"severity": sev, "top_signal": r["adverse_event"], "ror": float(r["ror"]),
            "case_count": r["case_count"], "evidence_level": r["evidence_level"]}


def _known_lookup(a: str, b: str):
    """L1/L7 supplement: curated known_interactions table."""
    with cursor() as cur:
        cur.execute(
            """SELECT severity, mechanism, clinical_effect, evidence_source
               FROM known_interactions
               WHERE (lower(drug_name)=%s AND lower(substance_name)=%s)
                  OR (lower(drug_name)=%s AND lower(substance_name)=%s) LIMIT 1""",
            (a.lower(), b.lower(), b.lower(), a.lower()))
        r = cur.fetchone()
    return ({"severity": (r["severity"] or "moderate").lower(),
             "mechanism": r["mechanism"], "detail": r["evidence_source"]} if r else None)


def _engine(live: bool = True) -> CascadeEngine:
    """Build the cascade engine. live=True wires L2 to the OpenFDA label API
    (best-effort with offline fallback); L6 FAERS + L1/L7 known_interactions are local."""
    openfda = None
    if live:
        try:
            from src.live_apis import make_live_hooks
            openfda = make_live_hooks(enable=True)
        except Exception:
            openfda = None
    return CascadeEngine(faers_lookup=_faers_lookup, drugbank_lookup=_known_lookup,
                         openfda_lookup=openfda)


def _meds_and_subs(patient_id: int):
    with cursor() as cur:
        cur.execute("SELECT generic_name, drug_name FROM medications "
                    "WHERE patient_id=%s AND active=TRUE", (patient_id,))
        meds = [(r["generic_name"] or r["drug_name"]).lower() for r in cur.fetchall()]
        cur.execute("SELECT substance_name FROM substance_use WHERE patient_id=%s",
                    (patient_id,))
        subs = [r["substance_name"].lower() for r in cur.fetchall()]
        cur.execute("SELECT primary_diagnosis, age_group FROM patients WHERE patient_id=%s",
                    (patient_id,))
        p = cur.fetchone() or {}
    return meds, subs, (p.get("primary_diagnosis") or ""), p.get("age_group")


def _persist(patient_id, check_type, interactions):
    with cursor(commit=True) as cur:
        for i in interactions:
            cur.execute(
                """INSERT INTO cascade_results (patient_id, check_type, drug_a, drug_b,
                       severity, levels_triggered, source_details, confidence)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                (patient_id, check_type, i["drug_a"], i["drug_b"], i["severity"],
                 sorted(set(i["levels_triggered"])), json.dumps(i["sources"]),
                 i["confidence"]))


def comprehensive_check(patient_id: int) -> dict[str, Any]:
    """All three interaction checks + compound-risk synthesis + screening queue.
    Backs the canonical run_comprehensive_interaction_check tool (server Tool 10)."""
    meds, subs, dx, age_grp = _meds_and_subs(patient_id)
    age = 70 if (age_grp or "").startswith(("65", "50")) else None
    result = _engine().comprehensive(meds, subs, dx, age)
    for kind, key in [("drug-drug", "drug_drug"), ("substance-drug", "substance_drug"),
                      ("substance-substance", "substance_substance")]:
        _persist(patient_id, kind, result[key])
    with cursor(commit=True) as cur:
        for a in result["compound_risk_alerts"]:
            cur.execute(
                """INSERT INTO compound_risk_alerts (patient_id, pattern_name,
                       alert_level, alert_text, triggered_by) VALUES (%s,%s,%s,%s,%s)""",
                (patient_id, a["pattern_name"], a["alert_level"], a["alert_text"],
                 a["triggered_by"]))
        for s in result["screening_queue"]:
            cur.execute(
                """INSERT INTO screening_queue (patient_id, screening_type,
                       trigger_reason, urgency) VALUES (%s,%s,%s,%s)""",
                (patient_id, s["screening_type"], s["trigger_reason"], s["urgency"]))
    return {"patient_id": patient_id, **result}


def register_cascade_tools(mcp):
    @mcp.tool
    def check_substance_substance_interactions(patient_id: int) -> dict[str, Any]:
        """Check all of a patient's substances against each other (7-level cascade).
        Fixes the Case-14 gap where opioid+benzodiazepine returned no interaction."""
        _, subs, _, _ = _meds_and_subs(patient_id)
        from dataclasses import asdict
        ix = [asdict(i) for i in _engine().check_substance_substance(subs)]
        _persist(patient_id, "substance-substance", ix)
        return {"patient_id": patient_id, "n": len(ix), "interactions": ix}

    @mcp.tool
    def check_drug_drug_interactions_cascade(patient_id: int) -> dict[str, Any]:
        """Drug-drug interactions via the 7-level cascade."""
        meds, _, _, _ = _meds_and_subs(patient_id)
        from dataclasses import asdict
        ix = [asdict(i) for i in _engine().check_drug_drug(meds)]
        _persist(patient_id, "drug-drug", ix)
        return {"patient_id": patient_id, "n": len(ix), "interactions": ix}

    @mcp.tool
    def check_substance_drug_interactions_cascade(patient_id: int) -> dict[str, Any]:
        """Substance-drug interactions via the 7-level cascade (proxy matching)."""
        meds, subs, _, _ = _meds_and_subs(patient_id)
        from dataclasses import asdict
        ix = [asdict(i) for i in _engine().check_substance_drug(subs, meds)]
        _persist(patient_id, "substance-drug", ix)
        return {"patient_id": patient_id, "n": len(ix), "interactions": ix}

    @mcp.tool
    def compare_medication_options(patient_id: int, option_a: str,
                                   option_b: str) -> dict[str, Any]:
        """Compare two candidate medications against the patient's regimen + substances
        (e.g. Case 14: propranolol vs gabapentin)."""
        meds, subs, dx, _ = _meds_and_subs(patient_id)
        eng = _engine()
        from dataclasses import asdict

        def evaluate(cand):
            dd = eng.check_drug_drug(meds + [cand])
            sd = eng.check_substance_drug(subs, [cand])
            ix = [asdict(i) for i in dd + sd
                  if cand.lower() in (i.drug_a.lower(), i.drug_b.lower())]
            worst = max((i["severity"] for i in ix), key=lambda s: SEV_RANK[s], default="none")
            return ix, worst

        ixa, wa = evaluate(option_a)
        ixb, wb = evaluate(option_b)
        rec = (f"{option_a} (worst: {wa})" if SEV_RANK[wa] < SEV_RANK[wb]
               else f"{option_b} (worst: {wb})" if SEV_RANK[wb] < SEV_RANK[wa]
               else "comparable interaction burden")
        with cursor(commit=True) as cur:
            cur.execute(
                """INSERT INTO medication_comparisons (patient_id, option_a, option_b,
                       option_a_interactions, option_b_interactions, recommendation)
                   VALUES (%s,%s,%s,%s,%s,%s)""",
                (patient_id, option_a, option_b, json.dumps(ixa), json.dumps(ixb),
                 f"Lower interaction burden: {rec}"))
        return {"option_a": {"med": option_a, "worst": wa, "interactions": ixa},
                "option_b": {"med": option_b, "worst": wb, "interactions": ixb},
                "lower_burden": rec}

    @mcp.tool
    def get_cascade_summary(patient_id: int) -> dict[str, Any]:
        """Audit summary of all cascade results recorded for a patient."""
        with cursor() as cur:
            cur.execute(
                """SELECT check_type, drug_a, drug_b, severity, levels_triggered, confidence
                   FROM cascade_results WHERE patient_id=%s ORDER BY id DESC""", (patient_id,))
            rows = [dict(r) for r in cur.fetchall()]
        return {"patient_id": patient_id, "n": len(rows), "results": rows}

    @mcp.tool
    def query_faers_signals(drug_name: str, min_ror: float = 2.0,
                            limit: int = 25) -> list[dict[str, Any]]:
        """Query imported FAERS disproportionality signals for a drug."""
        with cursor() as cur:
            cur.execute(
                """SELECT drug_name, adverse_event, ror, ror_ci_lower, ror_ci_upper,
                          prr, case_count, evidence_level
                   FROM faers_signals WHERE lower(drug_name)=%s AND ror>=%s
                   ORDER BY ror DESC LIMIT %s""",
                (drug_name.lower(), min_ror, limit))
            return [dict(r) for r in cur.fetchall()]

    @mcp.tool
    def get_nsduh_risk_profile(substance_type: str, outcome: str = "AMI") -> list[dict[str, Any]]:
        """Population risk (predicted probability) for a substance profile from NSDUH."""
        with cursor() as cur:
            cur.execute(
                """SELECT profile_description, age_group, mental_health_outcome,
                          predicted_probability, risk_rank
                   FROM nsduh_risk_profiles
                   WHERE mental_health_outcome=%s AND lower(profile_description) LIKE %s
                   ORDER BY risk_rank LIMIT 20""",
                (outcome, f"%{substance_type.lower()}%"))
            return [dict(r) for r in cur.fetchall()]

    for name in ("run_gad7_screening", "run_phq9_screening", "run_beers_check"):
        _make_screening_tool(mcp, name)

    return mcp


def _make_screening_tool(mcp, name):
    THRESH = {"run_gad7_screening": ("GAD-7", 21, [(0, 4, "minimal"), (5, 9, "mild"),
              (10, 14, "moderate"), (15, 21, "severe")]),
              "run_phq9_screening": ("PHQ-9", 27, [(0, 4, "minimal"), (5, 9, "mild"),
              (10, 14, "moderate"), (15, 19, "mod-severe"), (20, 27, "severe")]),
              "run_beers_check": ("Beers", None, None)}
    label, maxs, bands = THRESH[name]

    if name == "run_beers_check":
        @mcp.tool
        def run_beers_check(patient_id: int) -> dict[str, Any]:  # type: ignore
            """Beers-criteria check for potentially inappropriate medications (age >=65)."""
            meds, subs, _, _ = _meds_and_subs(patient_id)
            from src.cascade import classes_of, _props
            flagged = [m for m in meds if classes_of(m) & {"benzodiazepine", "z_drug", "tca"}
                       or "anticholinergic" in _props(m)]
            return {"patient_id": patient_id, "screening": "Beers",
                    "flagged_medications": flagged,
                    "result": "PIM(s) present" if flagged else "no PIM detected"}
        return

    def tool(patient_id: int, total_score: int) -> dict[str, Any]:
        sev = next((b[2] for b in bands if b[0] <= total_score <= b[1]), "unknown")
        with cursor(commit=True) as cur:
            cur.execute(
                """INSERT INTO screening_results (patient_id, screening_type,
                       total_score, max_score, interpretation) VALUES (%s,%s,%s,%s,%s)""",
                (patient_id, label, total_score, maxs, sev))
        return {"patient_id": patient_id, "screening": label,
                "score": total_score, "max": maxs, "severity": sev}
    tool.__name__ = name
    tool.__doc__ = f"Record and interpret a {label} screening (score 0-{maxs})."
    mcp.tool(tool)
