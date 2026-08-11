"""Load a clinical scenario set into prism_db (patients + medications + substance_use).

The public repository ships only `scenarios/scenarios_synthetic.json` - fabricated cases
that exercise every cascade level. The private de-identified series used for the published
validation table lives in `PRISM/private/` and is not distributed; point --file at it to
reproduce the paper's numbers.

Usage
-----
    python -m src.db.load_scenarios                                  # synthetic (default)
    python -m src.db.load_scenarios --file private/scenarios_real.json
    python -m src.db.load_scenarios --replace                        # wipe existing cases first

`--replace` deletes dependent audit rows (cascade_results, compound_risk_alerts,
screening_queue, ...) for the patient_ids being reloaded, so the load is idempotent and a
re-run reproduces the same validation output rather than stacking duplicates.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DATABASE_URL", "postgresql://localhost/prism_db")

from src.db.connection import cursor  # noqa: E402

DEFAULT_FILE = ROOT / "scenarios" / "scenarios_synthetic.json"

# Discover dependents from the catalog rather than hardcoding them: the schema has grown
# from 24 to 29 tables across Path 3, and a stale hardcoded list either misses a new table
# (leaving orphan audit rows that corrupt the next validation run) or names one that has no
# patient_id at all (e.g. evidence_trail).
_DEPENDENTS_SQL = """
SELECT c.relname AS table_name
FROM pg_class c
JOIN pg_namespace n  ON n.oid = c.relnamespace
JOIN pg_attribute a  ON a.attrelid = c.oid
WHERE n.nspname = 'public'
  AND c.relkind = 'r'
  AND a.attname = 'patient_id'
  AND a.attnum > 0
  AND NOT a.attisdropped
  AND c.relname <> 'patients'
ORDER BY c.relname
"""


def _load_file(path: Path) -> list[dict]:
    with open(path) as fh:
        payload = json.load(fh)
    cases = payload.get("cases")
    if not cases:
        raise SystemExit(f"No 'cases' array in {path}")
    return cases


def _clear(cur, patient_ids: list[int]) -> None:
    cur.execute(_DEPENDENTS_SQL)
    tables = [r["table_name"] for r in cur.fetchall()]
    for table in tables:
        # Identifiers come from the catalog, not user input, so interpolation is safe here.
        cur.execute(f'DELETE FROM "{table}" WHERE patient_id = ANY(%s)', (patient_ids,))
    cur.execute("DELETE FROM patients WHERE patient_id = ANY(%s)", (patient_ids,))


def load(path: Path, replace: bool = False) -> int:
    cases = _load_file(path)
    ids = [c["case_id"] for c in cases]

    with cursor(commit=True) as cur:
        if replace:
            _clear(cur, ids)

        for case in cases:
            pid = case["case_id"]
            # Diagnoses are stored as one string because the cascade keyword-matches over
            # the free-text field (pregnan / anxiet / depress / dementia|tbi|cognitive).
            diagnosis = "; ".join(case.get("diagnoses", []))

            cur.execute(
                """INSERT INTO patients
                       (patient_id, first_name, last_name, sex, age_group,
                        primary_diagnosis, is_pregnant, planning_pregnancy)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (patient_id) DO UPDATE SET
                       sex                = EXCLUDED.sex,
                       age_group          = EXCLUDED.age_group,
                       primary_diagnosis  = EXCLUDED.primary_diagnosis,
                       is_pregnant        = EXCLUDED.is_pregnant,
                       planning_pregnancy = EXCLUDED.planning_pregnancy""",
                (pid, f"Case_{pid:02d}", "Case", case.get("sex"), case.get("age_group"),
                 diagnosis, case.get("is_pregnant", False), case.get("planning_pregnancy", False)),
            )

            for med in case.get("medications", []):
                cur.execute(
                    """INSERT INTO medications (patient_id, drug_name, generic_name, active)
                       VALUES (%s, %s, %s, TRUE)""",
                    (pid, med, med),
                )

            for sub in case.get("substances", []):
                cur.execute(
                    """INSERT INTO substance_use
                           (patient_id, substance_name, substance_category, frequency,
                            is_novel_substance)
                       VALUES (%s, %s, %s, %s, %s)""",
                    (pid, sub["name"], sub.get("category"), sub.get("frequency"),
                     sub.get("is_novel_substance", False)),
                )

        # patient_id values are supplied explicitly, so nextval() would otherwise collide
        # with them on the next natural INSERT.
        cur.execute("SELECT setval('patients_patient_id_seq', "
                    "(SELECT COALESCE(MAX(patient_id), 1) FROM patients))")

    return len(cases)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, default=DEFAULT_FILE,
                    help="scenario JSON to load (default: scenarios/scenarios_synthetic.json)")
    ap.add_argument("--replace", action="store_true",
                    help="delete these patient_ids and their audit rows before loading")
    args = ap.parse_args()

    if not args.file.exists():
        raise SystemExit(f"Scenario file not found: {args.file}")

    n = load(args.file, replace=args.replace)
    print(f"Loaded {n} cases from {args.file}")


if __name__ == "__main__":
    main()
