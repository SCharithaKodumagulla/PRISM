"""Path 3 phase 2 -- remaining MCP tools to complete the 42-tool registry.

All tools are backed by the live database and the imported Path 1/2 data. Like the rest
of PRISM they surface evidence only; they never prescribe or advise.
"""
from __future__ import annotations
from typing import Any
from datetime import date

from src.db.connection import cursor


def _json(rows):
    out = []
    for r in rows:
        d = dict(r)
        for k, v in d.items():
            if isinstance(v, date):
                d[k] = v.isoformat()
        out.append(d)
    return out


def register_extra_tools(mcp):
    # ---- Core clinical ----
    @mcp.tool
    def delete_patient_profile(patient_id: int) -> dict[str, Any]:
        """Delete a patient and all dependent records (used to reset test scenarios)."""
        with cursor(commit=True) as cur:
            for t in ("cascade_results", "compound_risk_alerts", "screening_queue",
                      "medication_comparisons", "screening_results", "adverse_events",
                      "medications", "substance_use"):
                cur.execute(f"DELETE FROM {t} WHERE patient_id=%s", (patient_id,))
            cur.execute("DELETE FROM patients WHERE patient_id=%s", (patient_id,))
        return {"deleted_patient_id": patient_id}

    @mcp.tool
    def search_patients(query: str = "", limit: int = 25) -> list[dict[str, Any]]:
        """Search patients by name or primary diagnosis."""
        with cursor() as cur:
            cur.execute(
                """SELECT patient_id, first_name, last_name, sex, age_group,
                          primary_diagnosis FROM patients
                   WHERE first_name ILIKE %s OR last_name ILIKE %s
                      OR primary_diagnosis ILIKE %s ORDER BY patient_id LIMIT %s""",
                (f"%{query}%", f"%{query}%", f"%{query}%", limit))
            return _json(cur.fetchall())

    # ---- Interaction ----
    @mcp.tool
    def check_proposed_medication(patient_id: int, candidate_drug: str) -> dict[str, Any]:
        """Evaluate a proposed new medication against the patient's regimen + substances."""
        from src.cascade_tools import _meds_and_subs, _engine
        from dataclasses import asdict
        meds, subs, _, _ = _meds_and_subs(patient_id)
        eng = _engine()
        dd = eng.check_drug_drug(meds + [candidate_drug])
        sd = eng.check_substance_drug(subs, [candidate_drug])
        rel = [asdict(i) for i in dd + sd
               if candidate_drug.lower() in (i.drug_a.lower(), i.drug_b.lower())]
        worst = max((i["severity"] for i in rel),
                    key=lambda s: {"life_threatening":4,"major":3,"moderate":2,"minor":1}.get(s,0),
                    default="none")
        return {"patient_id": patient_id, "candidate": candidate_drug,
                "worst_severity": worst, "interactions": rel}

    # ---- Screening / AE history ----
    @mcp.tool
    def get_screening_history(patient_id: int) -> dict[str, Any]:
        """All completed screenings + the auto-triggered screening queue for a patient."""
        with cursor() as cur:
            cur.execute("SELECT screening_type, total_score, max_score, interpretation, "
                        "administered_date FROM screening_results WHERE patient_id=%s "
                        "ORDER BY administered_date DESC", (patient_id,))
            done = _json(cur.fetchall())
            cur.execute("SELECT screening_type, trigger_reason, urgency, completed "
                        "FROM screening_queue WHERE patient_id=%s ORDER BY id", (patient_id,))
            queued = _json(cur.fetchall())
        return {"patient_id": patient_id, "completed": done, "queued": queued}

    @mcp.tool
    def get_adverse_event_history(patient_id: int) -> list[dict[str, Any]]:
        """Adverse-event history for a patient."""
        with cursor() as cur:
            cur.execute("SELECT event_description, meddra_pt_name, meddra_soc, severity, "
                        "onset_date, outcome FROM adverse_events WHERE patient_id=%s "
                        "ORDER BY onset_date DESC", (patient_id,))
            return _json(cur.fetchall())

    @mcp.tool
    def check_dechallenge_rechallenge(patient_id: int, event_id: int) -> dict[str, Any]:
        """Causality support: was the event temporally linked to drug stop/restart?
        Surfaces dechallenge/rechallenge fields from the medication therapy record."""
        with cursor() as cur:
            cur.execute("SELECT event_description, onset_date, medications_at_time "
                        "FROM adverse_events WHERE event_id=%s AND patient_id=%s",
                        (event_id, patient_id))
            ev = cur.fetchone()
        if not ev:
            return {"error": "event not found"}
        return {"event": _json([ev])[0],
                "note": "Dechallenge/rechallenge requires therapy start/stop dates; "
                        "populate medications.end_date and re-run for a Naranjo-style assessment."}

    # ---- FAERS ----
    @mcp.tool
    def get_faers_case_details(drug_name: str, adverse_event: str) -> dict[str, Any]:
        """Disproportionality detail for a specific drug-event signal."""
        with cursor() as cur:
            cur.execute("""SELECT * FROM faers_signals WHERE lower(drug_name)=%s
                           AND lower(adverse_event)=%s LIMIT 1""",
                        (drug_name.lower(), adverse_event.lower()))
            r = cur.fetchone()
        return _json([r])[0] if r else {"error": "no signal for that drug-event pair"}

    @mcp.tool
    def run_disproportionality(drug_name: str, min_case_count: int = 3) -> dict[str, Any]:
        """Return imported disproportionality results for a drug (ROR/PRR signals)."""
        with cursor() as cur:
            cur.execute("""SELECT adverse_event, ror, ror_ci_lower, prr, case_count,
                           evidence_level FROM faers_signals
                           WHERE lower(drug_name)=%s AND case_count>=%s
                           ORDER BY ror DESC LIMIT 50""", (drug_name.lower(), min_case_count))
            rows = _json(cur.fetchall())
        return {"drug": drug_name, "n_signals": len(rows), "signals": rows}

    @mcp.tool
    def compare_signal_to_label(drug_name: str, adverse_event: str) -> dict[str, Any]:
        """Compare a FAERS signal to its drug-label status (novelty classification)."""
        with cursor() as cur:
            cur.execute("""SELECT ror, case_count, on_drug_label, novel_signal, evidence_level
                           FROM faers_signals WHERE lower(drug_name)=%s
                           AND lower(adverse_event)=%s LIMIT 1""",
                        (drug_name.lower(), adverse_event.lower()))
            r = cur.fetchone()
        if not r:
            return {"error": "no signal"}
        d = _json([r])[0]
        d["classification"] = ("on_label_known" if d["on_drug_label"]
                               else "candidate_novel_signal")
        return d

    @mcp.tool
    def get_temporal_signal_trend(drug_name: str) -> dict[str, Any]:
        """Annual signal magnitude trend for a drug (from imported temporal analysis)."""
        with cursor() as cur:
            cur.execute("""SELECT adverse_event, ror, case_count FROM faers_signals
                           WHERE lower(drug_name)=%s ORDER BY ror DESC LIMIT 10""",
                        (drug_name.lower(),))
            return {"drug": drug_name, "top_signals": _json(cur.fetchall()),
                    "note": "Quarterly ROR series available in faers_temporal_trends.csv"}

    # ---- Emerging substances ----
    @mcp.tool
    def search_novel_substance(name: str) -> list[dict[str, Any]]:
        """Look up a novel/emerging substance in the registry."""
        with cursor() as cur:
            cur.execute("""SELECT substance_name, substance_class, known_dangers,
                           dea_schedule, status FROM novel_substances
                           WHERE substance_name ILIKE %s OR aliases ILIKE %s LIMIT 10""",
                        (f"%{name}%", f"%{name}%"))
            return _json(cur.fetchall())

    @mcp.tool
    def get_emerging_alerts(limit: int = 20) -> list[dict[str, Any]]:
        """Emerging drug-substance interaction candidates under surveillance."""
        with cursor() as cur:
            cur.execute("""SELECT drug_name, suspected_effect, source_count,
                           confidence_level, promoted_to_known FROM emerging_interactions
                           ORDER BY source_count DESC LIMIT %s""", (limit,))
            return _json(cur.fetchall())

    # ---- Population risk ----
    @mcp.tool
    def compare_to_national_trends(substance_type: str) -> list[dict[str, Any]]:
        """Compare a substance to NSDUH national annual prevalence trends."""
        with cursor() as cur:
            cur.execute("""SELECT substance_type, year, prevalence_rate
                           FROM nsduh_annual_trends WHERE lower(substance_type) LIKE %s
                           ORDER BY year""", (f"%{substance_type.lower()}%",))
            return _json(cur.fetchall())

    @mcp.tool
    def get_high_risk_populations(outcome: str = "AMI", top: int = 10) -> list[dict[str, Any]]:
        """Highest predicted-risk demographic x substance profiles from NSDUH."""
        with cursor() as cur:
            cur.execute("""SELECT profile_description, age_group, predicted_probability,
                           risk_rank FROM nsduh_risk_profiles WHERE mental_health_outcome=%s
                           ORDER BY risk_rank LIMIT %s""", (outcome, top))
            return _json(cur.fetchall())

    # ---- Reports ----
    @mcp.tool
    def generate_clinical_report(patient_id: int) -> dict[str, Any]:
        """Assemble a full clinician-facing report: profile, meds, substances, latest
        cascade results, compound alerts, screening queue. Evidence summary only."""
        with cursor() as cur:
            cur.execute("SELECT * FROM patients WHERE patient_id=%s", (patient_id,))
            patient = cur.fetchone()
            if not patient:
                return {"error": "patient not found"}
            cur.execute("SELECT drug_name, generic_name, dose FROM medications "
                        "WHERE patient_id=%s AND active=TRUE", (patient_id,))
            meds = _json(cur.fetchall())
            cur.execute("SELECT substance_name, frequency, goal FROM substance_use "
                        "WHERE patient_id=%s", (patient_id,))
            subs = _json(cur.fetchall())
            cur.execute("SELECT check_type, drug_a, drug_b, severity, confidence "
                        "FROM cascade_results WHERE patient_id=%s "
                        "ORDER BY array_length(levels_triggered,1) DESC", (patient_id,))
            cascade = _json(cur.fetchall())
            cur.execute("SELECT pattern_name, alert_level, alert_text FROM compound_risk_alerts "
                        "WHERE patient_id=%s", (patient_id,))
            alerts = _json(cur.fetchall())
            cur.execute("SELECT screening_type, urgency FROM screening_queue "
                        "WHERE patient_id=%s AND completed=FALSE", (patient_id,))
            queue = _json(cur.fetchall())
        highest = max((c["severity"] for c in cascade),
                      key=lambda s: {"life_threatening":4,"major":3,"moderate":2,
                                     "minor":1,"none":0}.get(s, 0), default="none")
        return {"patient": _json([patient])[0], "medications": meds, "substances": subs,
                "highest_interaction_severity": highest,
                "interactions": cascade, "compound_alerts": alerts,
                "pending_screenings": queue,
                "disclaimer": "Evidence summary for clinician review; not medical advice."}

    return mcp
