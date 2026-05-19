"""Tests for the Oracle/DuckDB behavioral-diff catalog.

Pins:
  - every entry emits a WARNING (not pass, not fail) until the engine ships
  - empty_string_is_null is present (the canonical case Kimi flagged)
  - every entry self-describes oracle_behavior + duckdb_behavior + workaround
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest
from harness.behavioral_diff import (
    BEHAVIORAL_DIFFS, BEHAVIORAL_DIFF_ENGINE_BUILT,
    run_diff, run_all, collect_warnings,
)


def test_engine_flag_is_still_false():
    """If someone flips BEHAVIORAL_DIFF_ENGINE_BUILT to True, the harness
    contract changes — every test below depends on warning-mode. This pin
    catches an accidental flip."""
    assert BEHAVIORAL_DIFF_ENGINE_BUILT is False


@pytest.mark.parametrize("diff", BEHAVIORAL_DIFFS,
                          ids=[d["name"] for d in BEHAVIORAL_DIFFS])
def test_diff_emits_warning_not_fake_pass(diff):
    """Until the engine ships, each case must emit a warning. A 'pass' here
    would be the tool faking a result it cannot actually verify."""
    r = run_diff(diff)
    assert r["pass"] is False, \
        f"{diff['name']}: faked a pass without an engine"
    assert r["warning"], \
        f"{diff['name']}: silent — must emit a warning instead"
    assert "NOT AUTOMATICALLY DETECTED" in r["warning"]


def test_empty_string_is_null_present():
    """The canonical case Kimi flagged from dialect_torture must also be
    represented here — behavioral_diff is the long-term home for it."""
    names = {d["name"] for d in BEHAVIORAL_DIFFS}
    assert "empty_string_is_null" in names


def test_every_entry_has_workaround():
    """A semantic difference without a workaround is just a complaint. Every
    entry must tell a downstream engineer how to write portable SQL."""
    for d in BEHAVIORAL_DIFFS:
        assert d.get("workaround"), f"{d['name']}: no workaround documented"
        assert d.get("oracle_behavior"), f"{d['name']}: no oracle_behavior"
        assert d.get("duckdb_behavior"), f"{d['name']}: no duckdb_behavior"


def test_collect_warnings_returns_one_per_entry():
    warnings = collect_warnings()
    assert len(warnings) == len(BEHAVIORAL_DIFFS)


def test_categories_cover_major_axes():
    """The catalog must span more than one axis of difference, otherwise it's
    just a fancy way to log a single bug."""
    cats = {d["category"] for d in BEHAVIORAL_DIFFS}
    # At minimum: null semantics, type cast, hierarchy, locking, row-limiting
    required = {"null_semantics", "type_cast", "hierarchy", "locking"}
    missing = required - cats
    assert not missing, f"missing behavioral-diff categories: {missing}"


def test_integration_with_certify_orchestrator():
    """The certify orchestrator must include behavioral_diff as a suite, and
    every entry must contribute to total_warnings — that's the gate that
    keeps the count honest on the certificate label."""
    from harness.certify import FDIConformanceCertification
    cert = FDIConformanceCertification(tool_version="test")
    report = cert.run_suite()
    suites = {r.suite for r in report.results}
    assert "behavioral_diff" in suites
    bd = next(r for r in report.results if r.suite == "behavioral_diff")
    # Warning count must equal entry count (every one is warning-only today)
    assert bd.warning_count == len(BEHAVIORAL_DIFFS)
    # Suite passed (warnings ≠ failures by design)
    assert bd.passed is True
