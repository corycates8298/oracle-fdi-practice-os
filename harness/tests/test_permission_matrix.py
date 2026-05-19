"""Tests for harness/permission_matrix.py — all 6+3 SCENARIOS classified."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest
from harness.permission_matrix import SCENARIOS, PermissionSimulator, expected_clean


@pytest.mark.parametrize("scenario", list(SCENARIOS.keys()))
def test_scenario_classification(scenario):
    """Every named scenario must produce the documented clean/violated state."""
    sim = PermissionSimulator(scenario=scenario)
    clean, violations = sim.run_check()
    want_clean = expected_clean(scenario)
    if want_clean:
        assert clean is True, f"{scenario} should be clean, got violations: {violations}"
        assert violations == []
    else:
        assert clean is False, f"{scenario} should fail, but no violations raised"
        assert len(violations) >= 1


def test_baseline_claude_ro_passes():
    sim = PermissionSimulator(scenario="baseline_claude_ro")
    clean, violations = sim.run_check()
    assert clean is True
    assert violations == []


def test_dba_creep_fails_with_named_role():
    sim = PermissionSimulator(scenario="dba_creep")
    clean, violations = sim.run_check()
    assert clean is False
    assert any("DBA" in v for v in violations)
    assert any("SELECT ANY TABLE" in v for v in violations)


def test_select_any_table_only_fails():
    """Kimi's exact assertion: SELECT ANY TABLE alone fails."""
    sim = PermissionSimulator(scenario="select_any_table_only")
    clean, _ = sim.run_check()
    assert clean is False


def test_missing_create_session_fails():
    """No CREATE SESSION = can't connect = hard fail."""
    sim = PermissionSimulator(scenario="missing_create_session")
    clean, violations = sim.run_check()
    assert clean is False
    assert any("CREATE SESSION" in v for v in violations)


def test_role_only_ok_passes():
    """Custom non-forbidden role is acceptable (harness v1.0)."""
    sim = PermissionSimulator(scenario="role_only_ok")
    clean, _ = sim.run_check()
    assert clean is True


def test_invalid_scenario_rejected():
    with pytest.raises(ValueError, match="unknown scenario"):
        PermissionSimulator(scenario="hocus_pocus")
