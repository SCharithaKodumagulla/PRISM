"""FastAPI bridge for the PRISM web UI (Path 3).

Exposes the cascade engine + imported Path 1/2 data over HTTP for the Next.js front end.
Read paths are query-only; the comprehensive check runs the 7-level cascade and persists
its audit trail. Evidence only -- no prescribing/advice.

Run:  ./venv/bin/uvicorn src.api.app:app --reload --port 8001
"""
from __future__ import annotations
from datetime import date
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from src.db.connection import cursor
from src.cascade_tools import comprehensive_check

app = FastAPI(title="PRISM API", version="3.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                   allow_headers=["*"])


def _json(rows):
    out = []
    for r in rows:
        d = dict(r)
        for k, v in d.items():
            if isinstance(v, date):
                d[k] = v.isoformat()
        out.append(d)
    return out


@app.get("/api/health")
def health():
    with cursor() as cur:
        cur.execute("SELECT count(*) c FROM patients")
        n = cur.fetchone()["c"]
        cur.execute("SELECT count(*) c FROM faers_signals")
        f = cur.fetchone()["c"]
    return {"status": "ok", "patients": n, "faers_signals": f}


@app.get("/api/dashboard")
def dashboard():
    with cursor() as cur:
        cur.execute("SELECT count(*) c FROM patients")
        patients = cur.fetchone()["c"]
        cur.execute("SELECT count(*) c FROM faers_signals WHERE signal_meets_criteria")
        signals = cur.fetchone()["c"]
        cur.execute("SELECT count(*) c FROM substance_substance_interactions")
        ssi = cur.fetchone()["c"]
        cur.execute("SELECT severity, count(*) c FROM cascade_results GROUP BY severity")
        sev = {r["severity"]: r["c"] for r in cur.fetchall()}
        cur.execute("SELECT pattern_name, count(*) c FROM compound_risk_alerts "
                    "GROUP BY pattern_name ORDER BY c DESC")
        alerts = _json(cur.fetchall())
    return {"patients": patients, "faers_signals": signals,
            "substance_substance_interactions": ssi,
            "severity_distribution": sev, "compound_alert_counts": alerts}


@app.get("/api/patients")
def patients():
    with cursor() as cur:
        cur.execute("SELECT patient_id, first_name, last_name, sex, age_group, "
                    "primary_diagnosis FROM patients ORDER BY patient_id")
        return _json(cur.fetchall())


@app.get("/api/patients/{pid}")
def patient(pid: int):
    with cursor() as cur:
        cur.execute("SELECT * FROM patients WHERE patient_id=%s", (pid,))
        p = cur.fetchone()
        if not p:
            raise HTTPException(404, "patient not found")
        cur.execute("SELECT drug_name, generic_name, dose, route FROM medications "
                    "WHERE patient_id=%s AND active=TRUE", (pid,))
        meds = _json(cur.fetchall())
        cur.execute("SELECT substance_name, frequency, goal FROM substance_use "
                    "WHERE patient_id=%s", (pid,))
        subs = _json(cur.fetchall())
    return {"patient": _json([p])[0], "medications": meds, "substances": subs}


@app.post("/api/patients/{pid}/check")
def comprehensive(pid: int):
    return comprehensive_check(pid)


@app.get("/api/faers/signals")
def faers_signals(drug: str = "", min_ror: float = 2.0, limit: int = 50):
    with cursor() as cur:
        if drug:
            cur.execute("""SELECT drug_name, adverse_event, ror, ror_ci_lower, ror_ci_upper,
                           prr, case_count, evidence_level FROM faers_signals
                           WHERE lower(drug_name)=%s AND ror>=%s ORDER BY ror DESC LIMIT %s""",
                        (drug.lower(), min_ror, limit))
        else:
            cur.execute("""SELECT drug_name, adverse_event, ror, case_count, evidence_level
                           FROM faers_signals WHERE signal_meets_criteria
                           ORDER BY case_count DESC LIMIT %s""", (limit,))
        return _json(cur.fetchall())


@app.get("/api/nsduh/high_risk")
def high_risk(outcome: str = "AMI", top: int = 15):
    with cursor() as cur:
        cur.execute("""SELECT profile_description, age_group, predicted_probability, risk_rank
                       FROM nsduh_risk_profiles WHERE mental_health_outcome=%s
                       ORDER BY risk_rank LIMIT %s""", (outcome, top))
        return _json(cur.fetchall())


@app.get("/api/nsduh/trends")
def trends(substance: str = "MRJYR"):
    with cursor() as cur:
        cur.execute("""SELECT substance_type, year, prevalence_rate FROM nsduh_annual_trends
                       WHERE substance_type=%s ORDER BY year""", (substance,))
        return _json(cur.fetchall())


@app.get("/api/substance_interactions")
def substance_interactions():
    with cursor() as cur:
        cur.execute("""SELECT substance_a, substance_b, severity, mechanism, clinical_effect,
                       fda_black_box, named_syndrome FROM substance_substance_interactions
                       ORDER BY CASE severity WHEN 'life_threatening' THEN 1 WHEN 'major'
                       THEN 2 ELSE 3 END""")
        return _json(cur.fetchall())


@app.get("/api/novel_substances")
def novel_substances():
    with cursor() as cur:
        cur.execute("""SELECT substance_name, substance_class, known_dangers, dea_schedule,
                       status FROM novel_substances ORDER BY first_detected_date DESC NULLS LAST""")
        return _json(cur.fetchall())
