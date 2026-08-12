"""Shared fixtures.

Tests are split into two groups:

* Engine tests construct `CascadeEngine` directly. It is DB-optional, so levels 1, 3, 4
  and 5 are exercised with no database at all.
* Integration tests need a seeded database and are skipped when one is unavailable, so
  `pytest` still passes on a clean checkout with no PostgreSQL.

Every test runs with PRISM_OFFLINE=1. Without it, whether cascade Level 2 (OpenFDA) fires
depends on network availability at run time, which makes assertions about
`levels_triggered` non-deterministic.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Must be set before importing anything that reads it at module scope.
os.environ["PRISM_OFFLINE"] = "1"
os.environ.setdefault("DATABASE_URL", "postgresql://localhost/prism_db")


@pytest.fixture(scope="session")
def engine():
    from src.cascade import CascadeEngine
    return CascadeEngine()


@pytest.fixture(scope="session")
def db():
    """A live, seeded database - or skip."""
    try:
        from src.db.connection import cursor
        with cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM known_interactions")
            if cur.fetchone()["n"] == 0:
                pytest.skip("database present but not seeded "
                            "(run: python -m src.db.seed --reference-only)")
        return True
    except pytest.skip.Exception:
        raise
    except Exception as exc:
        pytest.skip(f"no usable database: {type(exc).__name__}: {exc}")
