# Path 3 — MCP Integration with 7-Level Cascade

## Delivered (code-complete + verified against live `prism_db`)
- **5 new tables** (`src/db/migrations_path3.sql`): substance_substance_interactions,
  cascade_results, compound_risk_alerts, screening_queue, medication_comparisons → 24→29 tables.
- **7-level cascade engine** (`src/cascade.py`): L1 curated KB, L3 CYP, L4 pharmacodynamic
  stacks, L5 class combos work offline; L2 OpenFDA, L6 FAERS, L7 DrugBank/known_interactions
  are pluggable. Proxy matching (heroin→opioid, street benzos→benzo class). Compound-risk
  synthesis (triple CNS depression, naloxone candidacy, cocaethylene, Beers, teratogenicity…)
  and auto-screening triggers.
- **Substance-substance KB** — the Case-14 fix: opioid+benzo, opioid+alcohol (FDA black box),
  cocaine+alcohol (cocaethylene), speedball, etc.
- **Path 1/2 data imported** (`src/db/import_path3_data.py`): 47,103 FAERS signals,
  1,188 NSDUH risk-profile rows, 60 annual-trend rows, model coefficients → system_config,
  11 substance-substance interactions.
- **10 new cascade-backed MCP tools** (`src/cascade_tools.py`, wired in `server.py`):
  22 → **32 registered tools**. check_substance_substance_interactions,
  check_drug_drug/substance_drug_interactions_cascade, compare_medication_options,
  get_cascade_summary, query_faers_signals, get_nsduh_risk_profile,
  run_gad7/phq9_screening, run_beers_check. Tool 10 (run_comprehensive_interaction_check)
  now delegates to the cascade (all 3 checks + synthesis + screening queue, persisted to audit).

## VERIFIED — Case 14 regression (the #1 priority bug)
Patient 14 (benzodiazepines + opioids): **returns life_threatening** (was ZERO), triggered
across cascade levels [1,4,5,7], `fda_black_box=True`; compound alerts naloxone_candidacy +
opioid_polysubstance_stack and screening queue (DAST-10, CUDIT-R, naloxone_flag) persisted to
the audit tables. End-to-end through the live MCP server + PostgreSQL.

## Remaining (larger / infra / interactive — scope with project owner)
- 10 more MCP tools to reach the spec's 42 (FAERS case detail, emerging-substance registry,
  population-comparison, clinical-report generators) — most were never implemented (server had
  22, not the spec's claimed 35).
- Next.js 14 web app (8 pages) + FastAPI bridge.
- Live RxNav (L1 DDI) + OpenFDA (L2 label) cascade wiring (currently offline-pluggable hooks).
- Re-run all 14 clinical scenarios, score against the validation rubric, generate screenshots.

## Run
`brew services start postgresql@14` → `psql prism_db -f src/db/migrations_path3.sql` →
`DATABASE_URL=postgresql://localhost/prism_db ./venv/bin/python src/db/import_path3_data.py` →
`./venv/bin/python src/cascade.py` (self-test) / `./venv/bin/python -m src.server` (MCP).
