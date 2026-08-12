"""Cascade engine tests.

These run without a database: CascadeEngine's curated levels (1, 3, 4, 5) are pure
in-process logic, which is exactly the part where a silent regression would change a
clinical severity without anything failing loudly.
"""
from __future__ import annotations

import pytest


def levels_and_count(result):
    ix = result["drug_drug"] + result["substance_drug"] + result["substance_substance"]
    return sorted({lvl for i in ix for lvl in i["levels_triggered"]}), len(ix)


# ---------------------------------------------------------------------------
# The Case 14 regression - the reason the cascade exists
# ---------------------------------------------------------------------------

def test_case14_benzo_plus_opioid_is_life_threatening(engine):
    r = engine.comprehensive(
        ["escitalopram", "quetiapine"],
        ["opioids", "benzodiazepines", "cannabis"],
        "substance-induced mood disorder (depression); generalized anxiety disorder (anxiety)",
        None,
    )
    assert r["highest_severity"] == "life_threatening"


def test_case14_raises_naloxone_and_polysubstance_alerts(engine):
    r = engine.comprehensive(
        ["escitalopram", "quetiapine"],
        ["opioids", "benzodiazepines", "cannabis"], "", None,
    )
    patterns = {a["pattern_name"] for a in r["compound_risk_alerts"]}
    assert "naloxone_candidacy" in patterns
    assert "opioid_polysubstance_stack" in patterns


# ---------------------------------------------------------------------------
# Self-pairing: a drug does not interact with itself
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("meds", [
    ["valproic acid", "haloperidol", "haloperidol"],   # duplicate entry
    ["Haloperidol", "haloperidol "],                   # case + whitespace variants
    ["quetiapine", "QUETIAPINE"],
])
def test_duplicate_medications_do_not_self_pair(engine, meds):
    """Regression: combinations() over a raw list produced (haloperidol, haloperidol),
    which matched the Level 4 pharmacodynamic-stacking rules and was reported as a real
    interaction. Real medication lists contain duplicates routinely."""
    dup = engine.comprehensive(meds, [], "", None)
    uniq = engine.comprehensive(list(dict.fromkeys(m.strip().lower() for m in meds)), [], "", None)
    assert levels_and_count(dup) == levels_and_count(uniq)


def test_duplicate_substances_do_not_self_pair(engine):
    dup = engine.comprehensive([], ["alcohol", "alcohol"], "", None)
    assert levels_and_count(dup) == ([], 0)


# ---------------------------------------------------------------------------
# Known-dangerous combinations must fire
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("substances,expected_alert", [
    (["opioids", "benzodiazepines"], "opioid_polysubstance_stack"),
    (["cocaine", "alcohol"], "cocaethylene_risk"),
])
def test_known_dangerous_substance_pairs_alert(engine, substances, expected_alert):
    r = engine.comprehensive([], substances, "", None)
    patterns = {a["pattern_name"] for a in r["compound_risk_alerts"]}
    assert expected_alert in patterns


def test_opioid_benzodiazepine_is_at_least_major(engine):
    r = engine.comprehensive([], ["opioids", "benzodiazepines"], "", None)
    assert r["highest_severity"] in ("major", "life_threatening")


# ---------------------------------------------------------------------------
# Severity ordering and output shape
# ---------------------------------------------------------------------------

def test_no_agents_yields_nothing(engine):
    r = engine.comprehensive([], [], "", None)
    assert r["highest_severity"] == "none"
    assert levels_and_count(r) == ([], 0)


def test_result_shape_is_stable(engine):
    r = engine.comprehensive(["quetiapine"], ["alcohol"], "anxiety", 70)
    for key in ("drug_drug", "substance_drug", "substance_substance",
                "compound_risk_alerts", "screening_queue", "highest_severity"):
        assert key in r, f"missing key {key} in comprehensive() result"


def test_every_interaction_reports_its_evidence_levels(engine):
    """Confidence scales with the number of independent levels that fire, so an
    interaction with no levels recorded would silently corrupt the confidence grade."""
    r = engine.comprehensive(["quetiapine", "tramadol"], ["alcohol", "opioids"], "", 70)
    ix = r["drug_drug"] + r["substance_drug"] + r["substance_substance"]
    assert ix, "expected at least one interaction for this combination"
    for i in ix:
        assert i["levels_triggered"], f"interaction without levels_triggered: {i}"
        assert i.get("severity"), f"interaction without severity: {i}"


# ---------------------------------------------------------------------------
# Offline determinism
# ---------------------------------------------------------------------------

def test_offline_mode_is_active_during_tests():
    from src.live_apis import offline, make_live_hooks
    assert offline() is True
    assert make_live_hooks() is None


def test_level_2_never_fires_offline(engine):
    """Level 2 is OpenFDA. Offline it must not appear, or results stop being reproducible."""
    r = engine.comprehensive(["warfarin", "fluconazole"], ["alcohol"], "", None)
    levels, _ = levels_and_count(r)
    assert 2 not in levels


def test_repeated_runs_are_identical(engine):
    a = engine.comprehensive(["escitalopram", "quetiapine"], ["opioids", "benzodiazepines"], "", None)
    b = engine.comprehensive(["escitalopram", "quetiapine"], ["opioids", "benzodiazepines"], "", None)
    assert levels_and_count(a) == levels_and_count(b)
    assert a["highest_severity"] == b["highest_severity"]
