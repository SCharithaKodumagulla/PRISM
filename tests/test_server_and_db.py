"""MCP tool-surface and database integration tests.

The database tests skip cleanly when no seeded PostgreSQL is available, so a bare checkout
still passes. CI provides one.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

# The published tool count. If this changes, it should change deliberately - the number is
# quoted in the README, CITATION.cff and the architecture docs.
EXPECTED_TOOL_COUNT = 47


@pytest.fixture(scope="module")
def tools():
    import src.server as server
    return asyncio.run(server.mcp.list_tools())


def test_expected_number_of_tools_registers(tools):
    assert len(tools) == EXPECTED_TOOL_COUNT, (
        f"tool count changed: {len(tools)} vs documented {EXPECTED_TOOL_COUNT}. "
        "Update README.md, CITATION.cff and docs/00_ARCHITECTURE_AND_MCP.md together."
    )


def test_tool_names_are_unique(tools):
    names = [t.name for t in tools]
    dupes = {n for n in names if names.count(n) > 1}
    assert not dupes, f"duplicate tool names registered: {dupes}"


def test_every_tool_has_a_description(tools):
    """An MCP host picks tools by description; a blank one is effectively unusable."""
    missing = [t.name for t in tools if not (t.description or "").strip()]
    assert not missing, f"tools with no description: {missing}"


def test_core_cascade_tools_are_present(tools):
    names = {t.name for t in tools}
    for required in ("run_comprehensive_interaction_check",
                     "check_substance_substance_interactions",
                     "query_faers_signals",
                     "get_nsduh_risk_profile"):
        assert required in names, f"missing core tool: {required}"


# ---------------------------------------------------------------------------
# Synthetic scenario set
# ---------------------------------------------------------------------------

def test_synthetic_scenarios_file_is_valid():
    path = ROOT / "scenarios" / "scenarios_synthetic.json"
    payload = json.loads(path.read_text())
    cases = payload["cases"]
    assert len(cases) == 14
    assert [c["case_id"] for c in cases] == list(range(1, 15))
    for c in cases:
        assert isinstance(c["medications"], list)
        assert isinstance(c["substances"], list)
        for s in c["substances"]:
            assert "name" in s, f"substance without a name in case {c['case_id']}"


def test_synthetic_case_14_keeps_the_regression_signature():
    """Case 14 is the benzodiazepine + opioid case. If the synthetic data loses that
    combination, the regression test above would pass against a case that no longer
    represents the bug it guards."""
    payload = json.loads((ROOT / "scenarios" / "scenarios_synthetic.json").read_text())
    c14 = next(c for c in payload["cases"] if c["case_id"] == 14)
    names = {s["name"] for s in c14["substances"]}
    assert "opioids" in names and "benzodiazepines" in names


def test_synthetic_case_13_has_no_medications():
    """Case 13 deliberately exercises the substance-only path."""
    payload = json.loads((ROOT / "scenarios" / "scenarios_synthetic.json").read_text())
    c13 = next(c for c in payload["cases"] if c["case_id"] == 13)
    assert c13["medications"] == []


def test_no_real_clinical_material_is_distributed():
    """The private case series must never be committed."""
    assert not (ROOT / "Scenarios.docx").exists()
    tracked = ROOT / "scenarios"
    assert not list(tracked.glob("*real*"))


# ---------------------------------------------------------------------------
# Database integration
# ---------------------------------------------------------------------------

def test_reference_knowledge_base_is_populated(db):
    """What `seed --reference-only` provides: the curated interaction KB and safety flags.

    This is the only reference data available to a standalone PRISM checkout.
    """
    from src.db.connection import cursor
    with cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM known_interactions")
        assert cur.fetchone()["n"] > 0, "run: python -m src.db.seed --reference-only"
        cur.execute("SELECT COUNT(*) AS n FROM drug_safety_flags")
        assert cur.fetchone()["n"] > 0


def test_cross_phase_imports_when_present(db):
    """What `import_path3_data.py` provides: substance-substance pairs plus the Phase 1
    and Phase 2 exports.

    Skipped in this repository's CI by design. Those inputs live in the Phase 1 and Phase 2
    repositories, so a standalone PRISM checkout has no way to produce them - the umbrella
    repo (PRISM-Platform) is where the three phases are wired together and where this path
    is exercised end to end.
    """
    from src.db.connection import cursor
    with cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM substance_substance_interactions")
        if cur.fetchone()["n"] == 0:
            pytest.skip("cross-phase data not imported (run src/db/import_path3_data.py)")
        cur.execute("SELECT COUNT(*) AS n FROM faers_signals")
        assert cur.fetchone()["n"] > 0, "substance KB present but FAERS signals missing"
        cur.execute("SELECT COUNT(*) AS n FROM nsduh_risk_profiles")
        assert cur.fetchone()["n"] > 0, "substance KB present but NSDUH profiles missing"


def test_scenario_loader_is_idempotent(db):
    """Re-loading must not stack duplicate medications or substances - otherwise a second
    validation run silently reports different interaction counts."""
    from src.db.connection import cursor
    from src.db.load_scenarios import load

    path = ROOT / "scenarios" / "scenarios_synthetic.json"

    def counts():
        with cursor() as cur:
            cur.execute("SELECT (SELECT COUNT(*) FROM patients) AS p, "
                        "(SELECT COUNT(*) FROM medications) AS m, "
                        "(SELECT COUNT(*) FROM substance_use) AS s")
            r = cur.fetchone()
            return (r["p"], r["m"], r["s"])

    load(path, replace=True)
    first = counts()
    load(path, replace=True)
    assert counts() == first


def test_schema_has_the_path3_cascade_tables(db):
    from src.db.connection import cursor
    with cursor() as cur:
        cur.execute("""SELECT table_name FROM information_schema.tables
                       WHERE table_schema = 'public'""")
        tables = {r["table_name"] for r in cur.fetchall()}
    for required in ("cascade_results", "compound_risk_alerts", "screening_queue",
                     "substance_substance_interactions", "medication_comparisons"):
        assert required in tables, f"missing Path 3 table: {required}"
