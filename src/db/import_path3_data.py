"""Path 3 data integration: seed substance-substance KB + import Path 1/2 outputs.

  * substance_substance_interactions  <- cascade.SUBSTANCE_SUBSTANCE_KB (Case-14 fix data)
  * nsduh_risk_profiles               <- Path1 nsduh_risk_profiles.csv
  * nsduh_annual_trends               <- Path1 nsduh_annual_trends.csv
  * system_config                     <- Path1 nsduh_model_coefficients.json (real-time scoring)
  * faers_signals                     <- Path2 faers_drug_substance_signals.csv

Idempotent: each target is TRUNCATEd before load. DECIMAL columns are clipped to fit.
"""
from __future__ import annotations
import json, os, sys
from pathlib import Path
import csv
import psycopg2
import psycopg2.extras

# Phase 1 and Phase 2 are separate repositories. The historical default assumed all three
# were siblings under Projects_CSK, which breaks the moment PRISM is cloned on its own, so
# the locations are overridable:
#
#   NSDUH_RESULTS=/path/to/NSDUH-Pipeline/corrected/results
#   FAERS_RESULTS=/path/to/FAERS-Pharmacovigilance/pipeline/results
#
# Under the umbrella repo (PRISM-Project), the Phase1/Phase2/Phase3 layout resolves
# without either.
ROOT = Path(__file__).resolve().parents[3]   # PRISM-Project

_NSDUH_CANDIDATES = [
    ROOT / "Phase1" / "corrected" / "results",              # PRISM-Project layout
    ROOT / "NSDUH" / "corrected" / "results",               # legacy sibling checkout
    ROOT / "NSDUH-Pipeline" / "corrected" / "results",      # cloned by repo name
]
_FAERS_CANDIDATES = [
    ROOT / "Phase2" / "pipeline" / "results",               # PRISM-Project layout
    ROOT / "FAERS" / "pipeline" / "results",                # legacy sibling checkout
    ROOT / "FAERS-Pharmacovigilance" / "pipeline" / "results",  # cloned by repo name
]


def _resolve(env_var: str, candidates: list[Path], label: str) -> Path:
    override = os.environ.get(env_var)
    if override:
        p = Path(override).expanduser().resolve()
        if not p.is_dir():
            raise SystemExit(f"{env_var}={p} is not a directory")
        return p
    for c in candidates:
        if c.is_dir():
            return c
    raise SystemExit(
        f"Could not locate the {label} results directory.\n"
        f"Looked in:\n" + "".join(f"  {c}\n" for c in candidates) +
        f"Set {env_var} to the correct path, e.g.\n"
        f"  {env_var}=/path/to/{label}/results python src/db/import_path3_data.py"
    )


NSDUH = _resolve("NSDUH_RESULTS", _NSDUH_CANDIDATES, "NSDUH (Phase 1)")
FAERS = _resolve("FAERS_RESULTS", _FAERS_CANDIDATES, "FAERS (Phase 2)")
DB = os.environ.get("DATABASE_URL", "postgresql://localhost/prism_db")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # PRISM/src
from cascade import SUBSTANCE_SUBSTANCE_KB  # noqa


def clip(v, max_abs):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    if v != v:  # NaN
        return None
    return max(-max_abs, min(max_abs, v))


def main():
    conn = psycopg2.connect(DB)
    conn.autocommit = False
    cur = conn.cursor()

    # 1) substance_substance_interactions
    cur.execute("TRUNCATE substance_substance_interactions RESTART IDENTITY")
    n = 0
    for (a, b), rule in SUBSTANCE_SUBSTANCE_KB:
        cur.execute(
            """INSERT INTO substance_substance_interactions
               (substance_a, substance_b, severity, mechanism, clinical_effect,
                fda_black_box, named_syndrome, source, evidence_level, management)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (a, b, rule.severity, rule.mechanism, rule.clinical_effect, rule.black_box,
             rule.syndrome or None, "PRISM curated KB", "A",
             "Avoid combination; if unavoidable, monitor and counsel on overdose risk"))
        n += 1
    print(f"substance_substance_interactions: {n} rows")

    # 2) nsduh_risk_profiles  (long-form: one row per outcome)
    rp = NSDUH / "nsduh_risk_profiles.csv"
    if rp.exists():
        cur.execute("TRUNCATE nsduh_risk_profiles RESTART IDENTITY")
        rows = list(csv.DictReader(open(rp)))
        # rank by pred_AMI
        rows.sort(key=lambda r: float(r["pred_AMI"]), reverse=True)
        for rank, r in enumerate(rows, 1):
            for outc in ("AMI", "SMI", "MDE"):
                cur.execute(
                    """INSERT INTO nsduh_risk_profiles
                       (profile_description, age_group, substance_type,
                        mental_health_outcome, predicted_probability, risk_rank)
                       VALUES (%s,%s,%s,%s,%s,%s)""",
                    (r["profile"], r.get("age_band"), r["profile"], outc,
                     clip(r[f"pred_{outc}"], 9.9999), rank))
        print(f"nsduh_risk_profiles: {len(rows)*3} rows")

    # 3) nsduh_annual_trends
    at = NSDUH / "nsduh_annual_trends.csv"
    if at.exists():
        cur.execute("TRUNCATE nsduh_annual_trends RESTART IDENTITY")
        c = 0
        for r in csv.DictReader(open(at)):
            cur.execute(
                """INSERT INTO nsduh_annual_trends
                   (substance_type, mental_health_outcome, year, prevalence_rate)
                   VALUES (%s,%s,%s,%s)""",
                (r["variable"], None, int(r["year"]), clip(float(r["prevalence_pct"]) / 100, 9.9999)))
            c += 1
        print(f"nsduh_annual_trends: {c} rows")

    # 4) model coefficients -> system_config
    mc = NSDUH / "nsduh_model_coefficients.json"
    if mc.exists():
        coefs = json.load(open(mc))
        cur.execute("SELECT to_regclass('system_config')")
        if cur.fetchone()[0]:
            cur.execute("DELETE FROM system_config WHERE config_key = 'nsduh_model_coefficients'")
            cur.execute("SAVEPOINT sc")          # isolate so a mismatch can't undo prior loads
            try:
                cur.execute(
                    "INSERT INTO system_config (config_key, config_value) VALUES (%s,%s)",
                    ("nsduh_model_coefficients", json.dumps(coefs)))
                cur.execute("RELEASE SAVEPOINT sc")
                print("system_config: nsduh_model_coefficients stored")
            except Exception as e:
                cur.execute("ROLLBACK TO SAVEPOINT sc")
                print(f"system_config insert skipped (schema mismatch): {e}")

    # 5) faers_signals (import signal rows; clip DECIMAL(6,2))
    fs = FAERS / "faers_drug_substance_signals.csv"
    if fs.exists():
        cur.execute("TRUNCATE faers_signals RESTART IDENTITY")
        c = 0
        reader = csv.DictReader(open(fs))
        batch = []
        for r in reader:
            if r.get("signal_ror") not in ("True", "true", "1"):
                continue   # import the meeting-criteria signals
            batch.append((
                r["drug"], None, r["event"], None,
                clip(r["ror"], 9999.99), clip(r["ror_lo"], 9999.99),
                clip(r["ror_hi"], 9999.99), clip(r["prr"], 9999.99),
                int(float(r["a"])), True, (r.get("evidence_level") or "C")[0],
                bool(False), bool(False)))
            c += 1
        psycopg2.extras.execute_values(cur,
            """INSERT INTO faers_signals
               (drug_name, substance_name, adverse_event, meddra_pt_code,
                ror, ror_ci_lower, ror_ci_upper, prr, case_count,
                signal_meets_criteria, evidence_level, on_drug_label, novel_signal)
               VALUES %s""", batch, page_size=5000)
        print(f"faers_signals: {c} signal rows")

    conn.commit()
    # report
    for t in ("substance_substance_interactions", "nsduh_risk_profiles",
              "nsduh_annual_trends", "faers_signals"):
        cur.execute(f"SELECT count(*) FROM {t}")
        print(f"  {t}: {cur.fetchone()[0]:,}")
    cur.close(); conn.close()
    print("Path 3 data integration complete.")


if __name__ == "__main__":
    main()
