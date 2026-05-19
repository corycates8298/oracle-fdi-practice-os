"""Oracle-output parsing tests — Kimi's brittleness concern.

Real user_sys_privs returns rows that include the ADMIN_OPTION column.
If our classifier just does set-intersection over the raw text, a row like
'SELECT ANY TABLE YES' (admin_option=YES) won't match FORBIDDEN_SYS_PRIVS
which contains 'SELECT ANY TABLE'. That would silently let a DBA-creep slip
through the gate.

These tests exercise the parser AND the end-to-end raw-row → check pipeline.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest
from lab.bootstrap.grant_creep_check import (
    parse_user_sys_privs, parse_user_role_privs,
)
from harness.permission_matrix import RAW_ORACLE_SCENARIOS, run_raw_scenario


# ── Parser unit tests ─────────────────────────────────────────────

def test_parse_strips_admin_option_yes():
    rows = ["CREATE SESSION NO", "SELECT ANY TABLE YES", "UNLIMITED TABLESPACE NO"]
    parsed = parse_user_sys_privs(rows)
    assert parsed == ["CREATE SESSION", "SELECT ANY TABLE", "UNLIMITED TABLESPACE"], \
        f"unexpected: {parsed}"


# ── Kimi v1.0 critical-bug fix tests ──────────────────────────────

def test_select_any_table_with_admin_option():
    """CRITICAL — Kimi audit: 'SELECT ANY TABLE WITH ADMIN OPTION' must NOT
    bypass the forbidden check via incomplete suffix stripping."""
    from lab.bootstrap.grant_creep_check import check_grant_creep
    raw = ["SELECT ANY TABLE WITH ADMIN OPTION"]
    parsed = parse_user_sys_privs(raw)
    assert parsed == ["SELECT ANY TABLE"], f"escape bypassed: got {parsed!r}"
    # End-to-end: must be REFUSED by check_grant_creep
    clean, violations = check_grant_creep(
        lambda: parsed + ["CREATE SESSION"], lambda: [])
    assert clean is False, "SELECT ANY TABLE WITH ADMIN OPTION escaped the gate"
    assert any("SELECT ANY TABLE" in v for v in violations)


def test_dba_yes_yes():
    """CRITICAL — Kimi audit: 'DBA YES YES' (concatenated admin+default) must
    be normalized to 'DBA' so FORBIDDEN_ROLES catches it."""
    from lab.bootstrap.grant_creep_check import check_grant_creep
    raw = ["DBA YES YES"]
    parsed = parse_user_role_privs(raw)
    assert parsed == ["DBA"], f"DBA YES YES not normalized: got {parsed!r}"
    clean, violations = check_grant_creep(
        lambda: ["CREATE SESSION"], lambda: parsed)
    assert clean is False, "DBA escaped via YES YES suffix"
    assert any("DBA" in v for v in violations)


def test_inherit_any_privileges():
    """Kimi audit: privileges Oracle added post-12c (INHERIT ANY PRIVILEGES,
    USE ANY SQL TRANSLATION PROFILE, TRANSLATE ANY SQL) must NOT be silently
    dropped just because the first word is unfamiliar."""
    raw = ["INHERIT ANY PRIVILEGES"]
    parsed = parse_user_sys_privs(raw)
    assert parsed == ["INHERIT ANY PRIVILEGES"], \
        f"INHERIT ANY PRIVILEGES dropped: got {parsed!r}"
    # Also verify other modern privileges round-trip
    for priv in ["USE ANY SQL TRANSLATION PROFILE", "TRANSLATE ANY SQL",
                  "ADMINISTER KEY MANAGEMENT", "PURGE DBA_RECYCLEBIN"]:
        parsed = parse_user_sys_privs([priv])
        assert priv in parsed, f"modern priv dropped: {priv}"


def test_with_delegate_option_stripped():
    """Role grants can carry WITH DELEGATE OPTION."""
    raw = ["DBA WITH DELEGATE OPTION"]
    parsed = parse_user_role_privs(raw)
    assert parsed == ["DBA"]


def test_with_grant_option_stripped():
    """Object privs can carry WITH GRANT OPTION (rare for sys-priv views but
    appears in some Oracle releases)."""
    raw = ["SELECT ANY TABLE WITH GRANT OPTION"]
    parsed = parse_user_sys_privs(raw)
    assert parsed == ["SELECT ANY TABLE"]


def test_combined_admin_and_yes_no_chain():
    """'SELECT ANY TABLE WITH ADMIN OPTION YES' — concatenated forms."""
    raw = ["SELECT ANY TABLE WITH ADMIN OPTION YES"]
    parsed = parse_user_sys_privs(raw)
    assert parsed == ["SELECT ANY TABLE"]


def test_parse_handles_json_dict_rows():
    """SQLcl JSON output produces dicts."""
    rows = [
        {"privilege": "CREATE SESSION", "admin_option": "NO"},
        {"privilege": "SELECT ANY TABLE", "admin_option": "YES"},
    ]
    parsed = parse_user_sys_privs(rows)
    assert parsed == ["CREATE SESSION", "SELECT ANY TABLE"]


def test_parse_handles_uppercase_key_variant():
    rows = [{"PRIVILEGE": "CREATE SESSION"}]
    assert parse_user_sys_privs(rows) == ["CREATE SESSION"]


def test_parse_handles_tuple_rows():
    rows = [("CREATE SESSION", "NO"), ("SELECT ANY TABLE", "YES")]
    assert parse_user_sys_privs(rows) == ["CREATE SESSION", "SELECT ANY TABLE"]


def test_parse_strips_whitespace():
    rows = ["  CREATE SESSION   ", "  SELECT ANY TABLE  YES  "]
    parsed = parse_user_sys_privs(rows)
    assert parsed == ["CREATE SESSION", "SELECT ANY TABLE"]


def test_parse_filters_only_structural_noise():
    """Per Kimi audit: NO first-word whitelist. The parser trusts the row
    until proven otherwise. Only structural noise (None, empty, >5 words)
    is dropped — single uppercase tokens like 'GARBAGE_STRING' pass through
    because filtering them would have dropped real Oracle privileges like
    INHERIT ANY PRIVILEGES that didn't exist when the whitelist was authored.
    """
    rows = ["GARBAGE_STRING", "CREATE SESSION", "", None]
    parsed = parse_user_sys_privs(rows)
    # GARBAGE_STRING is structurally valid (1 word, uppercase) → kept
    # "" and None → dropped (structural noise)
    assert parsed == ["GARBAGE_STRING", "CREATE SESSION"]


def test_parse_drops_oversized_blobs():
    """A 'privilege' field containing >5 words is column-header garbage or a
    multi-row blob — those ARE dropped to avoid mis-classification."""
    rows = [
        "CREATE SESSION",
        "this is a six word string that cannot be a privilege",
    ]
    parsed = parse_user_sys_privs(rows)
    assert "CREATE SESSION" in parsed
    assert "THIS IS A SIX WORD STRING THAT CANNOT BE A PRIVILEGE" not in parsed


def test_parse_role_grants_basic():
    rows = ["DBA", "SELECT_CATALOG_ROLE"]
    assert parse_user_role_privs(rows) == ["DBA", "SELECT_CATALOG_ROLE"]


def test_parse_role_grants_dict_rows():
    rows = [{"granted_role": "DBA"}, {"GRANTED_ROLE": "SELECT_CATALOG_ROLE"}]
    assert parse_user_role_privs(rows) == ["DBA", "SELECT_CATALOG_ROLE"]


# ── End-to-end RAW Oracle row scenarios ───────────────────────────

def test_raw_baseline_admin_no_passes():
    """CREATE SESSION with admin_option=NO is the canonical baseline."""
    clean, violations, sys, roles = run_raw_scenario("raw_baseline_with_admin_option")
    assert clean is True, f"baseline should pass; got {violations}"
    assert sys == ["CREATE SESSION"]


def test_raw_select_any_table_with_admin_yes_caught():
    """The exact Kimi attack: SELECT ANY TABLE YES (with admin) must be caught."""
    clean, violations, sys, roles = run_raw_scenario("raw_select_any_table_with_admin")
    assert clean is False, "must refuse SELECT ANY TABLE regardless of admin option"
    assert any("SELECT ANY TABLE" in v for v in violations)
    # Parser must have normalized the suffix
    assert "SELECT ANY TABLE" in sys
    assert "SELECT ANY TABLE YES" not in sys


def test_raw_select_any_table_no_admin_caught():
    """admin_option=NO doesn't help — privilege is still forbidden."""
    clean, violations, _, _ = run_raw_scenario("raw_select_any_table_no_admin")
    assert clean is False


def test_raw_json_format_dba_creep_caught():
    """Dict-shaped SQLcl JSON rows are parsed correctly."""
    clean, violations, sys, roles = run_raw_scenario("raw_json_format_dba_creep")
    assert clean is False
    assert "DBA" in roles
    assert "SELECT ANY TABLE" in sys
    assert any("DBA" in v for v in violations)
    assert any("SELECT ANY TABLE" in v for v in violations)


def test_raw_tuple_format_clean():
    """Tuple-shaped rows (some cursor APIs) parse cleanly."""
    clean, violations, sys, roles = run_raw_scenario("raw_tuple_format_clean")
    assert clean is True


def test_raw_whitespace_normalized():
    """Extra whitespace doesn't break the matcher."""
    clean, violations, sys, _ = run_raw_scenario("raw_extra_whitespace")
    assert clean is False    # contains SELECT ANY TABLE
    assert "SELECT ANY TABLE" in sys
