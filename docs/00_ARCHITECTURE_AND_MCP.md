# PRISM — System Architecture & the MCP Layer
*Polysubstance Risk & Interaction Surveillance for Mental-health prescribing*

This document explains **what the system is, where every part lives, and how the MCP
works** — written so it can drop into an NSF proposal's "Approach / Technical Plan."

---

## 1. One-paragraph thesis (for the Project Summary)
People with substance use disorders are routinely prescribed psychotropic medications,
yet clinical decision-support systems (CDSS) check *drug–drug* interactions while ignoring
*drug–substance* and *substance–substance* risk — the latter being the dominant driver of
overdose mortality (opioid + benzodiazepine, opioid + alcohol). PRISM is a clinical
reasoning layer that grounds a large language model in (1) a **population risk model**
estimated from NSDUH 2020–2024 with correct complex-survey methodology, (2) a **real-world
safety-signal database** mined from 7.47M FAERS reports, and (3) a **7-level evidence
cascade** that fuses curated pharmacology, FDA labeling, enzyme/transporter kinetics,
pharmacodynamic stacking, and disproportionality signals into a single, auditable,
confidence-graded interaction assessment. It is delivered both as a **Model Context
Protocol (MCP) server** (so any LLM agent can use it as a safe tool) and as a **web
platform** for patients and physicians.

---

## 2. Repository map (the "paths for each")
```
Projects_CSK/
├── NSDUH/      PHASE 1 — population epidemiology      (git repo, branch merged to main)
│   └── corrected/        01..07 pipeline + survey_design.py + METHODS.md
│       └── results/      model coefficients, risk profiles, trends, tables, figures
│   └── docs → see PRISM/docs/01_PHASE1_NSDUH.md
├── FAERS/      PHASE 2 — pharmacovigilance            (git repo, branch merged to main)
│   └── pipeline/         01,03,05,06 + substance_detection.py + METHODS.md
│       └── results/      faers_drug_substance_signals.csv, tables, figures
│   └── docs → see PRISM/docs/02_PHASE2_FAERS.md
└── PRISM/      PHASE 3 — MCP integration + platform   (git repo, branches merged to main)
    ├── src/
    │   ├── server.py          MCP server (FastMCP, 47 tools)
    │   ├── cascade.py         7-level cascade engine (DB-optional, unit-testable)
    │   ├── cascade_tools.py   DB-backed cascade MCP tools
    │   ├── extra_tools.py     remaining registry tools
    │   ├── live_apis.py       OpenFDA (L2) + RxNorm live hooks
    │   ├── api/app.py         FastAPI bridge for the web UI
    │   └── db/                schema.sql, migrations_path3.sql, import_path3_data.py
    ├── web/                   Next.js 14 app (8 pages, Tailwind, Recharts)
    ├── validate_scenarios.py  14-clinical-scenario validation harness
    └── docs/                  THIS folder — 00..05
```

---

## 3. The MCP layer — what it is and how it works

### 3.1 What MCP is
The **Model Context Protocol** is an open standard (Anthropic, 2024) that lets an LLM host
(Claude Desktop, Claude Code, or any MCP client) call external **tools** and read
**resources** through a typed JSON interface. An MCP *server* advertises a set of tools;
the model decides when to call them and incorporates the structured results into its
reasoning. Crucially, the *evidence comes from the tool, not the model* — which is exactly
what a safety-critical CDSS requires.

### 3.2 PRISM as an MCP server
`PRISM/src/server.py` builds a `FastMCP("prism")` instance and registers **47 tools**
(`@mcp.tool`). Tools fall into eight families: core clinical CRUD, interaction checking
(the cascade), screening, adverse events, FAERS pharmacovigilance, emerging substances,
population risk, and reporting. Each tool is a thin, typed function that reads/writes
`prism_db` and/or invokes the cascade engine.

Transport:
- `python -m src.server` → **stdio** transport (how Claude Desktop launches it).
- `python -m src.server --http` → **HTTP** transport on :8000 (for remote/agent use).

Registration in an MCP host (e.g. Claude Desktop `claude_desktop_config.json`):
```json
{ "mcpServers": {
    "prism": {
      "command": "/path/PRISM/venv/bin/python",
      "args": ["-m", "src.server"],
      "cwd": "/path/PRISM",
      "env": { "DATABASE_URL": "postgresql://localhost/prism_db" }
}}}
```

### 3.3 A request, end to end
1. Clinician (in natural language, to the LLM host): *"New patient, 70, on alprazolam and
   gabapentin, drinking daily and using heroin — safe to add quetiapine?"*
2. The LLM plans tool calls: `create_patient_profile` → `add_medication`×N →
   `add_substance`×N (each **auto-queues** AUDIT/DAST/etc.) → `check_proposed_medication`
   and `run_comprehensive_interaction_check`.
3. `run_comprehensive_interaction_check` (server Tool 10 → `cascade_tools.comprehensive_check`)
   runs **three** checks (drug–drug, substance–drug, substance–substance) through the
   **7-level cascade**, then **compound-risk synthesis** (e.g. *triple CNS-depressant stack*,
   *naloxone candidacy*), and writes an **audit trail** to `cascade_results`,
   `compound_risk_alerts`, `screening_queue`.
4. The LLM receives structured JSON (severity, `levels_triggered`, per-source detail,
   confidence) and renders a clinician-facing summary — **evidence only, never a directive.**

### 3.4 Why this is the grant's intellectual core
- **Grounding & safety:** the model cannot hallucinate an interaction; it can only report
  what a cascade level returned, each tagged with its evidence source and level.
- **Confidence by corroboration:** severity is the max across levels; confidence scales
  with the *number of independent levels* that fire (1→low … 4+→very_high).
- **Auditability:** every assessment is persisted with the exact levels and sources that
  produced it — essential for a regulated CDSS and for reproducible science.
- **Dual surface:** the *same* engine serves an LLM (MCP) and humans (web), so a single
  validated evidence core powers both autonomous and human-in-the-loop workflows.

---

## 4. How the three phases connect (data flow)
- **Phase 1 (NSDUH)** produces `nsduh_model_coefficients.json` (logistic risk model) +
  `nsduh_risk_profiles.csv` + `nsduh_annual_trends.csv` → imported into `prism_db` →
  surfaced by tools `get_nsduh_risk_profile`, `get_high_risk_populations`,
  `compare_to_national_trends`. This is the **population prior**: "how risky is this
  patient's profile at the national level?"
- **Phase 2 (FAERS)** produces `faers_drug_substance_signals.csv` (ROR/PRR/IC/EBGM) →
  imported into `faers_signals` → becomes **cascade Level 6** and tools
  `query_faers_signals`, `run_disproportionality`, `compare_signal_to_label`. This is the
  **real-world evidence**: "has this combination actually been reported to harm people?"
- **Phase 3 (PRISM)** fuses them in the cascade and exposes everything via MCP + web.

See `04_CASCADE_LEVELS_LITERATURE.md` for each level's method and citations, and
`05_DUAL_USE_PLATFORM.md` for the patient vs. physician experience.
