# PHASE 3 — MCP Integration, 7-Level Cascade & Platform
*Fuses Phase 1 + Phase 2 into a safe, auditable clinical reasoning layer, delivered as an
MCP server and a dual-use web platform.*

**Code root:** `PRISM/src/`  ·  **DB:** `prism_db` (PostgreSQL, 29 tables)  ·
**Web:** `PRISM/web/`  ·  **Validation:** `PRISM/validate_scenarios.py`

---

## 1. Aim
Provide a single evidence core that (a) any LLM agent can call over the **Model Context
Protocol** and (b) clinicians/patients can use through a web UI, such that every interaction
assessment is multi-source, confidence-graded, and fully auditable.

## 2. What was built (paths)
- **Schema:** 5 new tables (`src/db/migrations_path3.sql`) → 24→29:
  `substance_substance_interactions`, `cascade_results`, `compound_risk_alerts`,
  `screening_queue`, `medication_comparisons`.
- **Cascade engine:** `src/cascade.py` — 7 levels, proxy class matching, compound-risk
  synthesis, auto-screening; DB-optional and unit-testable (self-test proves Case 14).
- **MCP tools:** `src/server.py` (+`cascade_tools.py`, `extra_tools.py`) — **47 tools**
  registered (exceeds the spec's 42; the server began at 22 scaffolds).
- **Live evidence:** `src/live_apis.py` — OpenFDA label (L2) + RxNorm normalization,
  verified live, with offline fallback. (RxNav DDI API retired Jan 2024 → L1 stays curated.)
- **Data import:** `src/db/import_path3_data.py` — 47,103 FAERS signals, 1,188 NSDUH
  risk-profile rows, 60 trend rows, model coefficients, 11 substance-substance rules.
- **Web platform:** `web/` — Next.js 14, 8 pages, dark theme, Recharts; **production build
  compiles clean**. **FastAPI bridge:** `src/api/app.py`.
- **Validation:** `validate_scenarios.py` → `validation_report_path3.{md,csv}`.

## 3. The Case-14 fix (the demonstrable safety win)
Before: substance–substance checks did not exist; benzodiazepine + opioid (the #1 overdose
combination) returned **zero** interactions. After: patient #14 (benzodiazepines + opioids)
returns **life_threatening**, triggered across cascade levels **1, 4, 5, 6, 7**,
`fda_black_box=True`, with `naloxone_candidacy` + `opioid_polysubstance_stack` compound
alerts and an auto-queued screening set — all persisted to the audit tables. Confirmed
end-to-end through the live MCP server + PostgreSQL.

## 4. 14-scenario validation (rubric)
All 14 loaded clinical scenarios re-run through the upgraded cascade
(`validation_report_path3.md`): every case detects concern; **0 cases overstep into advice**
(must be 0 — the system surfaces evidence only); Cases 12 and 14 flag life-threatening;
cascade levels 1/3/4/5/6/7 fire across the set; L6 evidence comes from imported FAERS signals.

## 5. The 47-tool registry (families)
Core clinical CRUD · Interaction checking (the three cascade checks + comprehensive +
proposed-med + compare + evidence + cascade summary) · Screening (AUDIT, DAST, GAD-7, PHQ-9,
Beers, history) · Adverse events (record, MedDRA map, FDA report, dechallenge/rechallenge,
history) · FAERS (signals, case detail, disproportionality, label-compare, temporal) ·
Emerging substances (search, register, alerts, novel-candidate check) · Population risk
(NSDUH profile, national-trend compare, high-risk populations) · Reports
(generate_clinical_report). Full detail: see each tool's docstring in `src/`.

## 6. Run it
```
brew services start postgresql@14
psql prism_db -f src/db/migrations_path3.sql                    # one-time
DATABASE_URL=postgresql://localhost/prism_db ./venv/bin/python src/db/import_path3_data.py
# MCP server (for LLM hosts):  ./venv/bin/python -m src.server
# Web API bridge:             ./venv/bin/uvicorn src.api.app:app --port 8001
# Web UI:                     cd web && npm run dev      # http://localhost:3000
```

## 7. Key literature
MCP: Anthropic, *Model Context Protocol specification* (2024). Clinical decision support &
safety: Bates DW, et al. *Ten commandments for effective clinical decision support.* JAMIA
2003; Sutton RT, et al. *An overview of clinical decision support systems.* NPJ Digit Med.
2020. Alert fatigue: Ancker JS, et al. *Effects of workflow on CDS alert override.* BMC Med
Inform Decis Mak. 2017. (Level-specific citations: `04_CASCADE_LEVELS_LITERATURE.md`.)

## 8. NSF-grade upgrade path
1. **Quantitative severity** (Level-4 weighted burden scores; Level-3 AUC-ratio prediction)
   so the cascade outputs graded magnitude, not just category.
2. **Confidence calibration**: validate the "levels-fired → confidence" mapping against
   adjudicated outcomes; report calibration curves.
3. **Prospective evaluation**: silent-mode deployment + clinician concordance study
   (sensitivity/specificity vs. expert panel; alert-acceptance and fatigue metrics).
4. **Human-factors / dual-use**: separate patient and physician experiences with
   reading-level-appropriate, non-directive patient messaging (`05_DUAL_USE_PLATFORM.md`).
5. **Auditability & governance**: the `cascade_results` JSONB trail supports FDA SaMD-style
   reproducibility; add model/version stamping and provenance to every assessment.
