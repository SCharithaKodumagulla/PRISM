-- PRISM database schema (22 tables)
-- Source: PRISM_full_system_spec.md

-- =============================================================
-- Core Clinical Tables
-- =============================================================

-- Table 1: Patient profiles
CREATE TABLE IF NOT EXISTS patients (
    patient_id SERIAL PRIMARY KEY,
    first_name VARCHAR(50),
    last_name VARCHAR(50),
    date_of_birth DATE,
    sex VARCHAR(10),
    race_ethnicity VARCHAR(50),
    age_group VARCHAR(20),
    insurance_type VARCHAR(30),
    primary_diagnosis VARCHAR(200),
    risk_tier VARCHAR(20),
    is_pregnant BOOLEAN DEFAULT FALSE,
    planning_pregnancy BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Table 2: Medications
CREATE TABLE IF NOT EXISTS medications (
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
CREATE TABLE IF NOT EXISTS substance_use (
    substance_id SERIAL PRIMARY KEY,
    patient_id INTEGER REFERENCES patients(patient_id),
    substance_name VARCHAR(100),
    substance_category VARCHAR(50),
    frequency VARCHAR(30),
    route_of_use VARCHAR(30),
    goal VARCHAR(30),
    last_use_date DATE,
    is_novel_substance BOOLEAN DEFAULT FALSE,
    novel_substance_source VARCHAR(50),
    created_at TIMESTAMP DEFAULT NOW()
);

-- Table 4: Known drug-substance interactions
CREATE TABLE IF NOT EXISTS known_interactions (
    interaction_id SERIAL PRIMARY KEY,
    drug_name VARCHAR(100),
    substance_name VARCHAR(100),
    severity VARCHAR(20),
    mechanism TEXT,
    clinical_effect TEXT,
    evidence_level VARCHAR(5),
    evidence_source VARCHAR(50),
    faers_ror DECIMAL(5,2),
    faers_ci_lower DECIMAL(5,2),
    faers_ci_upper DECIMAL(5,2),
    faers_case_count INTEGER,
    last_updated TIMESTAMP DEFAULT NOW()
);

-- Table 5: Adverse event records
CREATE TABLE IF NOT EXISTS adverse_events (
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

-- Table 6: Screening results
CREATE TABLE IF NOT EXISTS screening_results (
    screening_id SERIAL PRIMARY KEY,
    patient_id INTEGER REFERENCES patients(patient_id),
    screening_type VARCHAR(30),
    total_score INTEGER,
    max_score INTEGER,
    interpretation VARCHAR(100),
    responses JSONB,
    administered_date TIMESTAMP DEFAULT NOW()
);

-- =============================================================
-- NSDUH Risk Stratification Tables
-- =============================================================

-- Table 7: NSDUH population risk profiles
CREATE TABLE IF NOT EXISTS nsduh_risk_profiles (
    profile_id SERIAL PRIMARY KEY,
    profile_description TEXT,
    age_group VARCHAR(20),
    substance_type VARCHAR(50),
    mental_health_outcome VARCHAR(10),
    odds_ratio DECIMAL(5,2),
    ci_lower DECIMAL(5,2),
    ci_upper DECIMAL(5,2),
    year INTEGER,
    year_interaction_significant BOOLEAN,
    interaction_direction VARCHAR(20),
    sample_n INTEGER,
    predicted_probability DECIMAL(5,4),
    risk_rank INTEGER
);

-- Table 8: NSDUH annual trends
CREATE TABLE IF NOT EXISTS nsduh_annual_trends (
    trend_id SERIAL PRIMARY KEY,
    substance_type VARCHAR(50),
    mental_health_outcome VARCHAR(10),
    year INTEGER,
    prevalence_rate DECIMAL(5,4),
    odds_ratio DECIMAL(5,2),
    ci_lower DECIMAL(5,2),
    ci_upper DECIMAL(5,2)
);

-- =============================================================
-- FAERS Pharmacovigilance Tables
-- =============================================================

-- Table 9: FAERS signal database
CREATE TABLE IF NOT EXISTS faers_signals (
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
    signal_meets_criteria BOOLEAN,
    evidence_level VARCHAR(5),
    first_detected_date DATE,
    last_updated DATE,
    on_drug_label BOOLEAN DEFAULT FALSE,
    novel_signal BOOLEAN DEFAULT FALSE
);

-- Table 10: FAERS NLP extractions
CREATE TABLE IF NOT EXISTS faers_nlp_results (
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
CREATE TABLE IF NOT EXISTS faers_cases (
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

-- =============================================================
-- Emerging Substance Surveillance Tables
-- =============================================================

-- Table 12: Novel substance registry
CREATE TABLE IF NOT EXISTS novel_substances (
    novel_id SERIAL PRIMARY KEY,
    substance_name VARCHAR(100),
    aliases TEXT[],
    substance_class VARCHAR(50),
    chemical_name VARCHAR(200),
    has_icd_code BOOLEAN DEFAULT FALSE,
    icd_code VARCHAR(20),
    has_fda_warning BOOLEAN DEFAULT FALSE,
    dea_schedule VARCHAR(10),
    first_detected_date DATE,
    detection_source VARCHAR(50),
    pharmacological_class VARCHAR(100),
    known_dangers TEXT,
    estimated_prevalence VARCHAR(30),
    status VARCHAR(20),
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Table 13: Emerging substance mentions
CREATE TABLE IF NOT EXISTS substance_mentions (
    mention_id SERIAL PRIMARY KEY,
    novel_substance_id INTEGER REFERENCES novel_substances(novel_id),
    source_type VARCHAR(30),
    source_identifier VARCHAR(200),
    mention_date DATE,
    context_text TEXT,
    co_mentioned_drugs TEXT[],
    co_mentioned_effects TEXT[],
    geographic_region VARCHAR(50),
    confidence_score DECIMAL(3,2),
    extracted_at TIMESTAMP DEFAULT NOW()
);

-- Table 14: Emerging interaction candidates
CREATE TABLE IF NOT EXISTS emerging_interactions (
    candidate_id SERIAL PRIMARY KEY,
    novel_substance_id INTEGER REFERENCES novel_substances(novel_id),
    drug_name VARCHAR(100),
    suspected_effect TEXT,
    source_count INTEGER,
    sources TEXT[],
    first_reported DATE,
    last_reported DATE,
    confidence_level VARCHAR(20),
    pharmacological_plausibility TEXT,
    promoted_to_known BOOLEAN DEFAULT FALSE,
    promoted_date DATE,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Table 15: Social media surveillance results
CREATE TABLE IF NOT EXISTS social_media_surveillance (
    surveillance_id SERIAL PRIMARY KEY,
    platform VARCHAR(20),
    subreddit_or_channel VARCHAR(100),
    post_id VARCHAR(50),
    post_date TIMESTAMP,
    extracted_substances TEXT[],
    extracted_drugs TEXT[],
    extracted_effects TEXT[],
    mentions_combination BOOLEAN,
    sentiment VARCHAR(20),
    nlp_confidence DECIMAL(3,2),
    flagged_for_review BOOLEAN DEFAULT FALSE,
    reviewed BOOLEAN DEFAULT FALSE
);

-- Table 16: Poison control data
CREATE TABLE IF NOT EXISTS poison_control_reports (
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
CREATE TABLE IF NOT EXISTS toxicology_reports (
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
    source_system VARCHAR(50)
);

-- =============================================================
-- System Tables
-- =============================================================

-- Table 18: Data source status
CREATE TABLE IF NOT EXISTS data_sources (
    source_id SERIAL PRIMARY KEY,
    source_name VARCHAR(50),
    source_type VARCHAR(30),
    last_ingestion_date TIMESTAMP,
    records_ingested INTEGER,
    status VARCHAR(20),
    next_scheduled TIMESTAMP
);

-- Table 19: Alert log
CREATE TABLE IF NOT EXISTS alert_log (
    alert_id SERIAL PRIMARY KEY,
    alert_type VARCHAR(30),
    severity VARCHAR(20),
    message TEXT,
    related_substance VARCHAR(100),
    related_drug VARCHAR(100),
    triggered_by VARCHAR(50),
    acknowledged BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Table 20: Intervention records
CREATE TABLE IF NOT EXISTS clinical_interventions (
    intervention_id SERIAL PRIMARY KEY,
    patient_id INTEGER REFERENCES patients(patient_id),
    intervention_type VARCHAR(30),
    trigger_source VARCHAR(50),
    recommendation TEXT,
    outreach_draft TEXT,
    action_taken VARCHAR(50),
    outcome TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Table 21: Evidence audit trail
CREATE TABLE IF NOT EXISTS evidence_trail (
    trail_id SERIAL PRIMARY KEY,
    interaction_id INTEGER,
    evidence_type VARCHAR(30),
    evidence_source VARCHAR(50),
    evidence_detail TEXT,
    date_added TIMESTAMP DEFAULT NOW(),
    added_by VARCHAR(50)
);

-- Table 22: System configuration
CREATE TABLE IF NOT EXISTS system_config (
    config_key VARCHAR(50) PRIMARY KEY,
    config_value TEXT,
    description TEXT,
    updated_at TIMESTAMP DEFAULT NOW()
);

-- =============================================================
-- Auxiliary safety tables (extension beyond the 22-table spec)
-- =============================================================

-- Table 23: Drug-level safety flags (teratogens, BEERS-elderly,
-- hepatotoxic, QT-prolonging). These attach to a single drug rather
-- than a drug-substance pair, so they live outside known_interactions.
CREATE TABLE IF NOT EXISTS drug_safety_flags (
    flag_id SERIAL PRIMARY KEY,
    drug_name VARCHAR(100),
    flag_type VARCHAR(20),       -- teratogen, beers, hepatotox, qt, seizure_threshold
    severity VARCHAR(20),
    description TEXT,
    applies_when JSONB,          -- {min_age:65}, {pregnancy:true}, {planning_pregnancy:true}
    evidence_level VARCHAR(5),
    last_updated TIMESTAMP DEFAULT NOW()
);

-- Table 24: Patient lab results (numeric values with ULN/LLN bounds).
-- Drives lab-aware alerts (LFTs + hepatotoxic med, low K + QT med, etc.).
CREATE TABLE IF NOT EXISTS lab_results (
    lab_id SERIAL PRIMARY KEY,
    patient_id INTEGER REFERENCES patients(patient_id),
    lab_name VARCHAR(30),         -- AST, ALT, K, Na, Cr, eGFR, Mg, Hb, lithium_level, etc.
    value NUMERIC(10,2),
    unit VARCHAR(20),
    uln NUMERIC(10,2),            -- upper limit of normal
    lln NUMERIC(10,2),            -- lower limit of normal
    abnormal_flag VARCHAR(15),    -- high, low, critical_high, critical_low, normal
    drawn_date DATE,
    notes TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);
