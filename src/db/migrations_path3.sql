-- PATH 3 migration: 5 new tables (22 -> 27) for the 7-level cascade upgrade.

-- Table 23: substance-substance interactions (fixes Case 14: benzo+opioid)
CREATE TABLE IF NOT EXISTS substance_substance_interactions (
    id SERIAL PRIMARY KEY,
    substance_a VARCHAR(100),
    substance_b VARCHAR(100),
    severity VARCHAR(20),
    mechanism TEXT,
    clinical_effect TEXT,
    fda_black_box BOOLEAN DEFAULT FALSE,
    named_syndrome VARCHAR(100),
    source VARCHAR(50),
    evidence_level VARCHAR(5),
    management TEXT
);

-- Table 24: cascade audit trail
CREATE TABLE IF NOT EXISTS cascade_results (
    id SERIAL PRIMARY KEY,
    patient_id INTEGER REFERENCES patients(patient_id),
    check_type VARCHAR(30),
    drug_a VARCHAR(100),
    drug_b VARCHAR(100),
    severity VARCHAR(20),
    levels_triggered INTEGER[],
    source_details JSONB,
    confidence VARCHAR(20),
    created_at TIMESTAMP DEFAULT NOW()
);

-- Table 25: compound risk alerts
CREATE TABLE IF NOT EXISTS compound_risk_alerts (
    id SERIAL PRIMARY KEY,
    patient_id INTEGER REFERENCES patients(patient_id),
    pattern_name VARCHAR(50),
    alert_level VARCHAR(20),
    alert_text TEXT,
    triggered_by TEXT[],
    created_at TIMESTAMP DEFAULT NOW()
);

-- Table 26: screening queue
CREATE TABLE IF NOT EXISTS screening_queue (
    id SERIAL PRIMARY KEY,
    patient_id INTEGER REFERENCES patients(patient_id),
    screening_type VARCHAR(30),
    trigger_reason TEXT,
    urgency VARCHAR(20),
    auto_triggered BOOLEAN DEFAULT TRUE,
    completed BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Table 27: medication comparison results
CREATE TABLE IF NOT EXISTS medication_comparisons (
    id SERIAL PRIMARY KEY,
    patient_id INTEGER REFERENCES patients(patient_id),
    option_a VARCHAR(100),
    option_b VARCHAR(100),
    option_a_interactions JSONB,
    option_b_interactions JSONB,
    recommendation TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);
