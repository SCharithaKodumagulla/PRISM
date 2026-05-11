# PRISM: Pharmacovigilance and Real-time Interaction Surveillance through MCP

## Complete System Specification for NSF CAREER Proposal

---

## What PRISM Is

PRISM is a self-updating clinical intelligence system that detects drug-substance interactions, including interactions with substances that do not yet have ICD codes, FDA warnings, or drug label entries. It combines population-level epidemiological risk modeling, computational pharmacovigilance from FDA adverse event data, emerging substance surveillance from multiple real-time data streams, and clinical deployment through Model Context Protocol architecture with a web-based dashboard.

No system like this exists anywhere. Commercial clinical decision support checks drug-drug interactions. PRISM checks drug-substance interactions, including substances that appeared on the street last month.

---

## System Architecture (5 Layers)

```
LAYER 5: WEB INTERFACE + MCP CLINICAL DEPLOYMENT
    Dashboard for clinicians, UM nurses, pharmacists
    MCP conversational interface through Claude
    Real-time alerts, intervention recommendations

LAYER 4: CLINICAL INTELLIGENCE ENGINE
    Risk stratification (NSDUH-derived population priors)
    Evidence grading (Level A through D)
    Alert severity computation
    Intervention recommendation generation

LAYER 3: SIGNAL DETECTION + VALIDATION
    FAERS disproportionality analysis (ROR, PRR)
    Cross-source signal triangulation
    Temporal trend analysis
    Signal confidence scoring

LAYER 2: NLP EXTRACTION PIPELINES
    FAERS narrative extraction (clinical NER + substance detection)
    Reddit/social media extraction (harm reduction communities)
    Poison control report extraction
    DEA/NIDA alert extraction
    Medical examiner toxicology extraction

LAYER 1: DATA INGESTION
    FAERS quarterly files (FDA)
    NSDUH annual files (SAMHSA)
    OpenFDA API (real-time queries)
    Reddit API / Pushshift (harm reduction subreddits)
    NPDS poison control data
    DEA emerging threat reports
    CDC SUDORS overdose toxicology
    State medical examiner reports (Michigan)
```

---

## Database Schema (22 tables)

### Core Clinical Tables (from existing MCP server)

```sql
-- Table 1: Patient profiles
CREATE TABLE patients (
    patient_id SERIAL PRIMARY KEY,
    first_name VARCHAR(50),
    last_name VARCHAR(50),
    date_of_birth DATE,
    sex VARCHAR(10),
    race_ethnicity VARCHAR(50),
    age_group VARCHAR(20),
    insurance_type VARCHAR(30),
    primary_diagnosis VARCHAR(200),
    risk_tier VARCHAR(20),  -- computed from NSDUH profiles
    created_at TIMESTAMP DEFAULT NOW()
);

-- Table 2: Medications
CREATE TABLE medications (
    medication_id SERIAL PRIMARY KEY,
    patient_id INTEGER REFERENCES patients(patient_id),
    drug_name VARCHAR(100),
    generic_name VARCHAR(100),
    rxnorm_code VARCHAR(20),
    dose VARCHAR(50),
    route VARCHAR(30),
    frequency VARCHAR(50),
    prescriber VARCHAR(100),
    start_date DATE,
    end_date DATE,
    active BOOLEAN DEFAULT TRUE
);

-- Table 3: Substance use tracking
CREATE TABLE substance_use (
    substance_id SERIAL PRIMARY KEY,
    patient_id INTEGER REFERENCES patients(patient_id),
    substance_name VARCHAR(100),
    substance_category VARCHAR(50),  -- alcohol, cannabis, opioid, stimulant, sedative, novel, unknown
    frequency VARCHAR(30),
    route_of_use VARCHAR(30),
    goal VARCHAR(30),  -- abstinence, reduction, monitoring
    last_use_date DATE,
    is_novel_substance BOOLEAN DEFAULT FALSE,
    novel_substance_source VARCHAR(50),  -- which data stream detected it
    created_at TIMESTAMP DEFAULT NOW()
);

-- Table 4: Known drug-substance interactions
CREATE TABLE known_interactions (
    interaction_id SERIAL PRIMARY KEY,
    drug_name VARCHAR(100),
    substance_name VARCHAR(100),
    severity VARCHAR(20),  -- major, moderate, minor
    mechanism TEXT,
    clinical_effect TEXT,
    evidence_level VARCHAR(5),  -- A, B, C, D
    evidence_source VARCHAR(50),  -- drug_label, faers_signal, literature, case_report
    faers_ror DECIMAL(5,2),
    faers_ci_lower DECIMAL(5,2),
    faers_ci_upper DECIMAL(5,2),
    faers_case_count INTEGER,
    last_updated TIMESTAMP DEFAULT NOW()
);

-- Table 5: Adverse event records
CREATE TABLE adverse_events (
    event_id SERIAL PRIMARY KEY,
    patient_id INTEGER REFERENCES patients(patient_id),
    event_description TEXT,
    meddra_pt_code VARCHAR(20),
    meddra_pt_name VARCHAR(200),
    meddra_soc VARCHAR(200),
    severity VARCHAR(20),
    onset_date DATE,
    medications_at_time TEXT[],
    substances_at_time TEXT[],
    outcome VARCHAR(50),
    reporter_type VARCHAR(30),
    fda_report_generated BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Table 6: Screening results (AUDIT, DAST, custom)
CREATE TABLE screening_results (
    screening_id SERIAL PRIMARY KEY,
    patient_id INTEGER REFERENCES patients(patient_id),
    screening_type VARCHAR(30),
    total_score INTEGER,
    max_score INTEGER,
    interpretation VARCHAR(100),
    responses JSONB,
    administered_date TIMESTAMP DEFAULT NOW()
);
```

### NSDUH Risk Stratification Tables

```sql
-- Table 7: NSDUH population risk profiles
CREATE TABLE nsduh_risk_profiles (
    profile_id SERIAL PRIMARY KEY,
    profile_description TEXT,
    age_group VARCHAR(20),
    substance_type VARCHAR(50),
    mental_health_outcome VARCHAR(10),  -- AMI, SMI, MDE
    odds_ratio DECIMAL(5,2),
    ci_lower DECIMAL(5,2),
    ci_upper DECIMAL(5,2),
    year INTEGER,
    year_interaction_significant BOOLEAN,
    interaction_direction VARCHAR(20),  -- increasing, decreasing, stable
    sample_n INTEGER,
    predicted_probability DECIMAL(5,4),
    risk_rank INTEGER
);

-- Table 8: NSDUH annual trends
CREATE TABLE nsduh_annual_trends (
    trend_id SERIAL PRIMARY KEY,
    substance_type VARCHAR(50),
    mental_health_outcome VARCHAR(10),
    year INTEGER,
    prevalence_rate DECIMAL(5,4),
    odds_ratio DECIMAL(5,2),
    ci_lower DECIMAL(5,2),
    ci_upper DECIMAL(5,2)
);
```

### FAERS Pharmacovigilance Tables

```sql
-- Table 9: FAERS signal database
CREATE TABLE faers_signals (
    signal_id SERIAL PRIMARY KEY,
    drug_name VARCHAR(100),
    substance_name VARCHAR(100),
    adverse_event VARCHAR(200),
    meddra_pt_code VARCHAR(20),
    ror DECIMAL(6,2),
    ror_ci_lower DECIMAL(6,2),
    ror_ci_upper DECIMAL(6,2),
    prr DECIMAL(6,2),
    case_count INTEGER,
    signal_meets_criteria BOOLEAN,  -- ROR>2, CI_lower>1, n>=3
    evidence_level VARCHAR(5),
    first_detected_date DATE,
    last_updated DATE,
    on_drug_label BOOLEAN DEFAULT FALSE,
    novel_signal BOOLEAN DEFAULT FALSE  -- not on any drug label
);

-- Table 10: FAERS NLP extractions
CREATE TABLE faers_nlp_results (
    extraction_id SERIAL PRIMARY KEY,
    faers_caseid VARCHAR(20),
    narrative_text TEXT,
    extracted_drugs TEXT[],
    extracted_substances TEXT[],
    extracted_adverse_events TEXT[],
    substance_detection_confidence DECIMAL(3,2),
    extraction_date TIMESTAMP DEFAULT NOW()
);

-- Table 11: FAERS case details
CREATE TABLE faers_cases (
    case_id SERIAL PRIMARY KEY,
    faers_caseid VARCHAR(20),
    case_version INTEGER,
    report_date DATE,
    reporter_type VARCHAR(30),
    patient_age INTEGER,
    patient_sex VARCHAR(10),
    outcome_seriousness VARCHAR(30),
    drugs TEXT[],
    reactions TEXT[],
    indications TEXT[],
    has_narrative BOOLEAN,
    substances_mentioned TEXT[]
);
```

### Emerging Substance Surveillance Tables

```sql
-- Table 12: Novel substance registry
CREATE TABLE novel_substances (
    novel_id SERIAL PRIMARY KEY,
    substance_name VARCHAR(100),
    aliases TEXT[],  -- street names, brand names, chemical names
    substance_class VARCHAR(50),  -- synthetic_opioid, synthetic_cannabinoid, designer_benzo, stimulant, sedative, other
    chemical_name VARCHAR(200),
    has_icd_code BOOLEAN DEFAULT FALSE,
    icd_code VARCHAR(20),
    has_fda_warning BOOLEAN DEFAULT FALSE,
    dea_schedule VARCHAR(10),
    first_detected_date DATE,
    detection_source VARCHAR(50),  -- reddit, faers, poison_control, dea_alert, medical_examiner
    pharmacological_class VARCHAR(100),
    known_dangers TEXT,
    estimated_prevalence VARCHAR(30),  -- unknown, rare, emerging, established
    status VARCHAR(20),  -- monitoring, confirmed, urgent
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Table 13: Emerging substance mentions (multi-source)
CREATE TABLE substance_mentions (
    mention_id SERIAL PRIMARY KEY,
    novel_substance_id INTEGER REFERENCES novel_substances(novel_id),
    source_type VARCHAR(30),  -- reddit, faers_narrative, poison_control, dea_alert, news, medical_examiner
    source_identifier VARCHAR(200),  -- post URL, case ID, report ID
    mention_date DATE,
    context_text TEXT,
    co_mentioned_drugs TEXT[],
    co_mentioned_effects TEXT[],
    geographic_region VARCHAR(50),
    confidence_score DECIMAL(3,2),
    extracted_at TIMESTAMP DEFAULT NOW()
);

-- Table 14: Emerging interaction candidates
CREATE TABLE emerging_interactions (
    candidate_id SERIAL PRIMARY KEY,
    novel_substance_id INTEGER REFERENCES novel_substances(novel_id),
    drug_name VARCHAR(100),
    suspected_effect TEXT,
    source_count INTEGER,  -- number of independent sources reporting this
    sources TEXT[],  -- which data streams flagged it
    first_reported DATE,
    last_reported DATE,
    confidence_level VARCHAR(20),  -- preliminary, moderate, strong
    pharmacological_plausibility TEXT,
    promoted_to_known BOOLEAN DEFAULT FALSE,  -- when enough evidence, moves to known_interactions
    promoted_date DATE,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Table 15: Social media surveillance results
CREATE TABLE social_media_surveillance (
    surveillance_id SERIAL PRIMARY KEY,
    platform VARCHAR(20),  -- reddit, bluesky, drugs_forum
    subreddit_or_channel VARCHAR(100),
    post_id VARCHAR(50),
    post_date TIMESTAMP,
    extracted_substances TEXT[],
    extracted_drugs TEXT[],
    extracted_effects TEXT[],
    mentions_combination BOOLEAN,
    sentiment VARCHAR(20),  -- positive, negative, warning, question
    nlp_confidence DECIMAL(3,2),
    flagged_for_review BOOLEAN DEFAULT FALSE,
    reviewed BOOLEAN DEFAULT FALSE
);

-- Table 16: Poison control data
CREATE TABLE poison_control_reports (
    report_id SERIAL PRIMARY KEY,
    npds_case_id VARCHAR(30),
    report_date DATE,
    substance_reported VARCHAR(200),
    co_substances TEXT[],
    patient_age INTEGER,
    patient_sex VARCHAR(10),
    clinical_effects TEXT[],
    outcome VARCHAR(30),
    state VARCHAR(5),
    novel_substance_flag BOOLEAN DEFAULT FALSE
);

-- Table 17: Medical examiner toxicology
CREATE TABLE toxicology_reports (
    report_id SERIAL PRIMARY KEY,
    state VARCHAR(5),
    county VARCHAR(50),
    report_date DATE,
    cause_of_death VARCHAR(200),
    substances_detected TEXT[],
    novel_substances_detected TEXT[],
    prescribed_medications TEXT[],
    age INTEGER,
    sex VARCHAR(10),
    manner_of_death VARCHAR(30),
    source_system VARCHAR(50)  -- sudors, state_me, county_coroner
);
```

### System Tables

```sql
-- Table 18: Data source status
CREATE TABLE data_sources (
    source_id SERIAL PRIMARY KEY,
    source_name VARCHAR(50),
    source_type VARCHAR(30),
    last_ingestion_date TIMESTAMP,
    records_ingested INTEGER,
    status VARCHAR(20),  -- active, scheduled, error
    next_scheduled TIMESTAMP
);

-- Table 19: Alert log
CREATE TABLE alert_log (
    alert_id SERIAL PRIMARY KEY,
    alert_type VARCHAR(30),  -- new_signal, emerging_substance, interaction_upgrade, patient_risk
    severity VARCHAR(20),
    message TEXT,
    related_substance VARCHAR(100),
    related_drug VARCHAR(100),
    triggered_by VARCHAR(50),  -- which tool or pipeline
    acknowledged BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Table 20: Intervention records
CREATE TABLE clinical_interventions (
    intervention_id SERIAL PRIMARY KEY,
    patient_id INTEGER REFERENCES patients(patient_id),
    intervention_type VARCHAR(30),
    trigger_source VARCHAR(50),  -- known_interaction, emerging_signal, nsduh_risk, screening
    recommendation TEXT,
    outreach_draft TEXT,
    action_taken VARCHAR(50),
    outcome TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Table 21: Evidence audit trail
CREATE TABLE evidence_trail (
    trail_id SERIAL PRIMARY KEY,
    interaction_id INTEGER,
    evidence_type VARCHAR(30),
    evidence_source VARCHAR(50),
    evidence_detail TEXT,
    date_added TIMESTAMP DEFAULT NOW(),
    added_by VARCHAR(50)  -- system, manual, faers_pipeline, social_media_pipeline
);

-- Table 22: System configuration
CREATE TABLE system_config (
    config_key VARCHAR(50) PRIMARY KEY,
    config_value TEXT,
    description TEXT,
    updated_at TIMESTAMP DEFAULT NOW()
);
```

---

## MCP Tools (35 tools)

### Clinical Tools (existing 21, enhanced)

1. **create_patient_profile** - Create new patient with demographics
2. **get_patient_profile** - Full profile with risk tier
3. **add_medication** - Add prescribed medication with RxNorm lookup
4. **get_medications** - List active medications
5. **add_substance** - Track substance use (including novel substances)
6. **get_substances** - List tracked substances
7. **check_drug_drug_interactions** - Standard DDI checking
8. **check_drug_substance_interactions** - Check known interactions
9. **check_emerging_interactions** - Check emerging/candidate interactions for novel substances
10. **run_comprehensive_interaction_check** - All three checks combined
11. **run_audit_screening** - AUDIT alcohol screening
12. **run_dast_screening** - DAST drug screening
13. **record_adverse_event** - Document adverse event with MedDRA coding
14. **map_to_meddra** - Map symptom description to MedDRA preferred term
15. **generate_fda_report** - Create FDA-compatible ICSR
16. **get_risk_tier** - Compute patient risk tier from NSDUH profiles
17. **generate_intervention** - AI-powered intervention recommendation
18. **draft_provider_alert** - Draft alert for prescriber
19. **get_patient_timeline** - Chronological view of all events
20. **update_substance_goal** - Update treatment goals
21. **get_interaction_evidence** - Show evidence trail for any interaction

### FAERS Pharmacovigilance Tools

22. **query_faers_signals** - Query signal database by drug, substance, or adverse event
23. **get_faers_case_details** - Get full case details for a FAERS case
24. **run_disproportionality** - Compute ROR/PRR for a drug-substance-AE triple
25. **compare_signal_to_label** - Check if a signal is already on the drug label
26. **get_temporal_signal_trend** - Signal strength over time

### Emerging Substance Surveillance Tools

27. **search_novel_substance** - Look up a substance by name or alias
28. **register_novel_substance** - Add a new substance to the registry
29. **get_emerging_alerts** - Get recent emerging substance alerts
30. **get_substance_mention_sources** - Where has this substance been mentioned across data streams
31. **check_novel_interaction_candidates** - Any candidate interactions for a novel substance
32. **promote_to_known** - When enough evidence, promote emerging interaction to known database

### Population Risk Tools

33. **get_nsduh_risk_profile** - Lookup population risk for a demographic and substance profile
34. **compare_to_national_trends** - Compare patient profile to NSDUH national trends
35. **get_high_risk_populations** - List top risk profiles from NSDUH models

---

## NLP Pipelines (5 pipelines)

### Pipeline 1: FAERS Narrative Extraction
- Input: FAERS quarterly ASCII files, narrative text fields
- Process: Clinical NER (bert-base-uncased) extracts drug names, symptoms, adverse events. Substance detection module identifies alcohol, cannabis, cocaine, methamphetamine, heroin, illicit fentanyl, kratom, MDMA, AND novel substances from the novel_substances registry.
- Output: Drug-substance-AE triples stored in faers_nlp_results and fed into signal computation
- Schedule: Quarterly when new FAERS data released

### Pipeline 2: Social Media Surveillance
- Input: Reddit API (r/Drugs, r/researchchemicals, r/opiates, r/benzodiazepines, r/kratom, r/harmreduction), Bluesky
- Process: NLP extraction of substance mentions, drug co-mentions, reported effects. Pattern detection for new substance names. Geographic tagging where possible.
- Output: Substance mentions stored in social_media_surveillance. New substance names flagged for novel_substances registry.
- Schedule: Daily or weekly automated scan

### Pipeline 3: Poison Control Report Analysis
- Input: NPDS annual data, state-level poison control reports
- Process: Extract substance names, clinical effects, co-substances. Flag novel substances not in registry.
- Output: Stored in poison_control_reports. Cross-referenced with FAERS signals.
- Schedule: As data becomes available

### Pipeline 4: DEA/NIDA Alert Scraper
- Input: DEA Drug Alerts page, NIDA Emerging Trends page, state pharmacy board alerts
- Process: NLP extraction of new substance names, classifications, warnings
- Output: New entries in novel_substances registry with source attribution
- Schedule: Weekly automated check

### Pipeline 5: Medical Examiner Toxicology
- Input: CDC SUDORS data, Michigan medical examiner reports, county coroner toxicology
- Process: Extract all substances detected, flag novel ones, identify co-occurrence with prescribed medications
- Output: Stored in toxicology_reports. Novel substance-drug co-occurrences become emerging interaction candidates.
- Schedule: As data becomes available

---

## Signal Triangulation Logic

When a substance-drug combination appears in multiple independent data streams, the system escalates confidence:

```
1 source (e.g., Reddit only) -> "Preliminary mention" -> Monitor
2 sources (e.g., Reddit + FAERS) -> "Emerging signal" -> Flag for review
3+ sources (e.g., Reddit + FAERS + Poison Control) -> "Confirmed emerging signal" -> Add to emerging_interactions
FAERS ROR > 2 with CI > 1 and n >= 3 -> "Validated signal" -> Promote to known_interactions with evidence level C
Multiple FAERS signals + literature support -> Evidence level B
On drug label -> Evidence level A
```

---

## Web Interface Architecture

### Tech Stack
- Framework: Next.js 14 (App Router)
- Styling: Tailwind CSS
- Charts: Recharts
- Maps: Leaflet or Mapbox (for geographic substance surveillance)
- AI: Anthropic Claude API
- Backend: FastAPI connecting to PostgreSQL
- Deployment: Vercel (frontend) + Railway or Render (backend + DB)

### Pages

#### Page 1: Dashboard (/)
Clinical overview for the logged-in provider:
- Active patients with risk tiers
- Recent alerts (new signals, emerging substances)
- Quick actions (check interactions, run screening, view signals)

#### Page 2: Patient View (/patient/[id])
Full patient profile:
- Demographics, medications, substance use history
- Risk tier with NSDUH profile match
- Interaction check results (known + emerging)
- Screening history (AUDIT, DAST)
- Adverse event history
- Timeline view

#### Page 3: Interaction Checker (/check)
Interactive tool:
- Enter drug name + substance name
- System checks known interactions, then emerging interactions, then pharmacological plausibility
- Shows evidence trail with source attribution
- If novel substance detected, offers to register it

#### Page 4: Signal Database (/signals)
Browse all FAERS-validated signals:
- Filterable by drug, substance, adverse event, evidence level
- Signal detail view with ROR, case count, temporal trend
- Compare to drug label warnings
- Export for research

#### Page 5: Emerging Substance Tracker (/emerging)
Surveillance dashboard:
- Novel substances registry with aliases, classification, detection source
- Map showing geographic distribution of mentions
- Timeline showing when each substance first appeared in each data stream
- Candidate interactions with confidence levels
- Promotion queue (emerging signals ready for validation)

#### Page 6: Population Risk (/population)
NSDUH-derived analytics:
- Risk profiles ranked by predicted probability
- Temporal trends (2020-2024 interaction effects)
- Demographic breakdowns
- How population risk feeds into clinical alert severity

#### Page 7: FAERS Explorer (/faers)
Research tool for exploring FAERS data:
- Search by drug or substance
- View NLP extraction results from narratives
- Run custom disproportionality queries
- Temporal trend analysis

#### Page 8: Reports (/reports)
Generate clinical and research reports:
- Patient interaction report (for prescriber communication)
- FDA adverse event report (ICSR format)
- Signal summary report (for pharmacovigilance research)
- Population risk report (for grant applications)

---

## What Transfers from Existing Work

### From Path 1 (NSDUH - Student A):
- Survey-weighted logistic regression models -> nsduh_risk_profiles table
- Year-by-substance interaction results -> nsduh_annual_trends table
- Risk stratification profiles -> patient risk tier computation

### From Path 2 (FAERS NLP - Student B):
- Clinical NER pipeline -> Pipeline 1
- Drug normalization (brand to generic, fuzzy matching, RxNorm) -> All pipelines
- MedDRA hierarchy mapping -> adverse_events table, signal database
- Substance detection module -> Expanded for all pipelines
- Disproportionality analysis code -> Signal computation

### From Path 3 (MCP Server - existing):
- All 21 tools -> Tools 1-21 (enhanced)
- All 11 tables -> Tables 1-6 (expanded)
- PostgreSQL architecture -> Same
- Drug-substance interaction checking -> Enhanced with emerging substance layer

### From Reddit Pipeline (original, code available):
- Clinical NER model -> Shared across pipelines
- Text cleaning and preprocessing -> Adapted for each source
- Drug-ADR pair extraction -> Drug-substance-AE triple extraction
- Silver annotation framework -> Validation methodology
- Supervised ML ranker -> Signal confidence scoring

### New Code Required:
- Novel substance registry and management
- Multi-source ingestion pipelines (DEA, poison control, medical examiner)
- Signal triangulation logic
- Evidence grading automation
- Web interface (Next.js frontend)
- FastAPI backend connecting MCP to web
- Geographic surveillance mapping

---

## NSF CAREER Framing

### Research Thrust:
"Computational Detection of Emerging Drug-Substance Interactions through Multi-Source NLP Surveillance and Model Context Protocol Deployment"

### Intellectual Merit:
1. First system to detect drug-substance interactions for substances without ICD codes or FDA classification
2. Novel multi-source NLP surveillance architecture combining FAERS, social media, poison control, and toxicology data
3. Signal triangulation methodology for validating emerging interactions across independent data streams
4. MCP-based clinical deployment enabling conversational access to pharmacovigilance intelligence
5. Population-level risk integration using NSDUH temporal interaction models

### Broader Impacts:
1. Directly addresses the opioid crisis and emerging drug threats
2. Reduces preventable adverse events in SUD populations
3. Provides early warning for novel substances before formal classification
4. Trains students in computational pharmacovigilance (education plan)
5. Open-source MCP architecture transferable to other clinical domains

### Education Plan (required for CAREER):
- Course module on computational pharmacovigilance integrated into health informatics curriculum
- Undergraduate research experience through FAERS NLP pipeline development
- Graduate thesis projects on emerging substance surveillance
- Community workshop on drug interaction awareness for harm reduction organizations
- Phantom Student Detector as parallel MCP education application

### Budget Estimate (5 years, ~$500K/year):
- PI summer salary
- 2 graduate research assistants
- API and computing costs
- Database hosting
- Travel to conferences
- Undergraduate summer research stipends

### Timeline:
- Year 1: Complete FAERS pipeline, NSDUH models, expand MCP to 35 tools, build web interface
- Year 2: Deploy social media and poison control surveillance pipelines, validate signals
- Year 3: Clinical pilot with GVSU health partners, emerging substance tracker live
- Year 4: Multi-site validation, R01 application for scale-up
- Year 5: Open-source release, licensing pathway, educational materials published

---

## Claude Code Build Sequence

### Phase 1: Expand the existing MCP server
```bash
claude
> Expand the existing MCP server to include 22 database tables and 35 tools
> as specified in the PRISM spec. Start with the new tables (novel_substances,
> substance_mentions, emerging_interactions, social_media_surveillance,
> poison_control_reports, toxicology_reports), then build the new tools.
> Keep all existing tools working.
```

### Phase 2: Build the NLP pipelines
```bash
claude
> Build 5 NLP pipelines for PRISM: FAERS narrative extraction, social media
> surveillance (Reddit), poison control report analysis, DEA/NIDA alert
> scraping, and medical examiner toxicology extraction. Each pipeline should
> ingest data, run NLP extraction, and store results in the appropriate
> database tables. Include the signal triangulation logic.
```

### Phase 3: Build the web interface
```bash
claude
> Build a Next.js web interface for PRISM with 8 pages: dashboard, patient
> view, interaction checker, signal database, emerging substance tracker,
> population risk, FAERS explorer, and reports. Connect to the PostgreSQL
> backend through a FastAPI layer. Use Tailwind CSS, Recharts for charts,
> and dark professional theme.
```

### Phase 4: Connect everything
```bash
claude
> Connect the web interface to the MCP server backend. The web app should
> be able to call all 35 MCP tools through the FastAPI layer. Add real-time
> alert notifications when new signals or emerging substances are detected.
> Seed the database with realistic data for demonstration.
```
