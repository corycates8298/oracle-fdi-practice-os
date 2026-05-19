"""Security #4 — grant creep detection.

Kimi's required test:
    def test_select_any_table_caught():
        assert check_grant_creep(mock_conn_with_select_any)[0] is False
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest
from lab.bootstrap.grant_creep_check import (
    check_grant_creep, assert_no_grant_creep, GrantCreepError,
    FORBIDDEN_SYS_PRIVS, FORBIDDEN_ROLES, EXPECTED_SYS_PRIVS,
)


def test_clean_baseline_passes():
    """Bootstrap baseline (CREATE SESSION only) must pass cleanly."""
    clean, violations = check_grant_creep(
        fetch_sys_privs=lambda: ["CREATE SESSION"],
        fetch_role_grants=lambda: [],
    )
    assert clean is True
    assert violations == []


def test_select_any_table_caught():
    """Kimi's exact test — SELECT ANY TABLE must be refused."""
    clean, violations = check_grant_creep(
        fetch_sys_privs=lambda: ["CREATE SESSION", "SELECT ANY TABLE"],
        fetch_role_grants=lambda: [],
    )
    assert clean is False
    assert any("SELECT ANY TABLE" in v for v in violations)


def test_update_any_table_caught():
    clean, violations = check_grant_creep(
        fetch_sys_privs=lambda: ["CREATE SESSION", "UPDATE ANY TABLE"],
        fetch_role_grants=lambda: [],
    )
    assert clean is False
    assert any("UPDATE ANY TABLE" in v for v in violations)


def test_delete_any_table_caught():
    clean, violations = check_grant_creep(
        fetch_sys_privs=lambda: ["CREATE SESSION", "DELETE ANY TABLE"],
        fetch_role_grants=lambda: [],
    )
    assert clean is False


def test_dba_role_caught():
    clean, violations = check_grant_creep(
        fetch_sys_privs=lambda: ["CREATE SESSION"],
        fetch_role_grants=lambda: ["DBA"],
    )
    assert clean is False
    assert any("DBA" in v for v in violations)


def test_grant_any_privilege_caught():
    clean, violations = check_grant_creep(
        fetch_sys_privs=lambda: ["CREATE SESSION", "GRANT ANY PRIVILEGE"],
        fetch_role_grants=lambda: [],
    )
    assert clean is False


def test_become_user_caught():
    """BECOME USER allows impersonation — critical to block."""
    clean, violations = check_grant_creep(
        fetch_sys_privs=lambda: ["CREATE SESSION", "BECOME USER"],
        fetch_role_grants=lambda: [],
    )
    assert clean is False


def test_unexpected_privilege_creep_strict_only():
    """In strict_bootstrap_only mode, ANY priv not in whitelist fails.

    Per Kimi harness v1.0: in DEFAULT mode, custom non-forbidden privs are
    ACCEPTED. The strict mode is opt-in for environments that demand
    maximum hermeticity.
    """
    # Default mode: CREATE TABLE is not forbidden and not in baseline → ACCEPTED
    clean, violations = check_grant_creep(
        fetch_sys_privs=lambda: ["CREATE SESSION", "CREATE TABLE"],
        fetch_role_grants=lambda: [],
    )
    assert clean is True, f"default mode should accept non-forbidden custom priv; got {violations}"
    # Strict mode: same input now fails
    clean, violations = check_grant_creep(
        fetch_sys_privs=lambda: ["CREATE SESSION", "CREATE TABLE"],
        fetch_role_grants=lambda: [],
        strict_bootstrap_only=True,
    )
    assert clean is False
    assert any("CREATE TABLE" in v for v in violations)


def test_missing_create_session_fails():
    """CREATE SESSION is mandatory — without it the user can't connect."""
    clean, violations = check_grant_creep(
        fetch_sys_privs=lambda: [],
        fetch_role_grants=lambda: [],
    )
    assert clean is False
    assert any("CREATE SESSION" in v for v in violations)


def test_assert_raises_on_creep():
    """assert_no_grant_creep raises GrantCreepError on creep."""
    with pytest.raises(GrantCreepError, match="SELECT ANY TABLE"):
        assert_no_grant_creep(
            fetch_sys_privs=lambda: ["CREATE SESSION", "SELECT ANY TABLE"],
            fetch_role_grants=lambda: [],
            user_label="TEST_USER",
        )


def test_case_insensitive_input():
    """Names from Oracle come uppercase. Our check must be case-insensitive."""
    clean, _ = check_grant_creep(
        fetch_sys_privs=lambda: ["create session", "select any table"],
        fetch_role_grants=lambda: [],
    )
    assert clean is False


def test_forbidden_lists_immutable():
    """Frozen sets prevent runtime mutation of the denylist."""
    with pytest.raises(AttributeError):
        FORBIDDEN_SYS_PRIVS.add("EVIL")
