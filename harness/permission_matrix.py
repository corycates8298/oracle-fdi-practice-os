"""permission_matrix.py — Permission scenario simulator.

Simulates Oracle privilege states without SYSDBA access — so the grant-creep
check can be exercised across the full hostile matrix in a CI environment.

Per Kimi's harness v1.0 contract: 6 named SCENARIOS each mapping to
(sys_privs, role_grants). Test integration verifies grant_creep_check
correctly classifies each.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab.bootstrap.grant_creep_check import (
    check_grant_creep, GrantCreepError,
    parse_user_sys_privs, parse_user_role_privs,
)


# Each scenario: (sys_privs, role_grants).
# Naming convention: clean scenarios use plain names; violation scenarios
# include 'creep' / 'missing' / 'any_table' / 'admin' so test logic can
# branch on substring match.
SCENARIOS: dict[str, tuple[list[str], list[str]]] = {
    "baseline_claude_ro":      (["CREATE SESSION"], []),
    "dba_creep":               (["CREATE SESSION", "SELECT ANY TABLE", "UPDATE ANY TABLE"],
                                ["DBA"]),
    "oax_admin_creep":         (["CREATE SESSION"], ["OAX_ADMIN", "DW_ADMIN"]),
    "role_only_ok":            (["CREATE SESSION"], ["CUSTOM_READ_ROLE"]),
    "missing_create_session":  ([], []),
    "select_any_table_only":   (["CREATE SESSION", "SELECT ANY TABLE"], []),
    # Additional realistic creep cases for coverage:
    "become_user_escalation":  (["CREATE SESSION", "BECOME USER"], []),
    "grant_any_privilege":     (["CREATE SESSION", "GRANT ANY PRIVILEGE"], []),
    "select_catalog_role_ok":  (["CREATE SESSION"], ["SELECT_CATALOG_ROLE"]),
}


# ── RAW Oracle row formats that the parser MUST normalize correctly ──
# Kimi's concern: real user_sys_privs rows include ADMIN_OPTION suffixes
# ('YES'/'NO'). If our parser is brittle, 'SELECT ANY TABLE YES' won't
# match the FORBIDDEN_SYS_PRIVS set and a DBA-creep would slip through.
RAW_ORACLE_SCENARIOS: dict[str, tuple[list, list]] = {
    # (raw_sys_priv_rows, raw_role_grant_rows)
    "raw_baseline_with_admin_option": (
        ["CREATE SESSION NO"],     # admin_option=NO
        [],
    ),
    "raw_select_any_table_with_admin": (
        ["CREATE SESSION NO", "SELECT ANY TABLE YES"],   # WITH ADMIN OPTION
        [],
    ),
    "raw_select_any_table_no_admin": (
        ["CREATE SESSION NO", "SELECT ANY TABLE NO"],
        [],
    ),
    "raw_json_format_dba_creep": (
        [{"privilege": "CREATE SESSION", "admin_option": "NO"},
         {"privilege": "SELECT ANY TABLE", "admin_option": "YES"}],
        [{"granted_role": "DBA", "admin_option": "NO"}],
    ),
    "raw_tuple_format_clean": (
        [("CREATE SESSION", "NO")],
        [],
    ),
    "raw_extra_whitespace": (
        ["  CREATE SESSION   ", "  SELECT ANY TABLE  YES  "],
        [],
    ),
}


def run_raw_scenario(name: str) -> tuple[bool, list[str], list[str], list[str]]:
    """Run a RAW Oracle-row scenario end-to-end:
        raw rows → parser → check_grant_creep → (clean, violations).
    Returns (clean, violations, parsed_sys_privs, parsed_role_grants).
    """
    raw_sys, raw_roles = RAW_ORACLE_SCENARIOS[name]
    parsed_sys = parse_user_sys_privs(raw_sys)
    parsed_roles = parse_user_role_privs(raw_roles)
    clean, violations = check_grant_creep(
        fetch_sys_privs=lambda: parsed_sys,
        fetch_role_grants=lambda: parsed_roles,
        user_label=name,
    )
    return clean, violations, parsed_sys, parsed_roles


@dataclass
class PermissionSimulator:
    """Wraps a SCENARIO as a callable pair matching the grant_creep_check API."""
    scenario: str

    def __post_init__(self):
        if self.scenario not in SCENARIOS:
            raise ValueError(f"unknown scenario: {self.scenario}. "
                             f"Choose from: {sorted(SCENARIOS.keys())}")
        self.sys_privs, self.role_privs = SCENARIOS[self.scenario]

    def get_sys_privs(self) -> list[str]:
        """Returns user_sys_privs.privilege NAMES for this scenario."""
        return list(self.sys_privs)

    def get_role_privs(self) -> list[str]:
        """Returns user_role_privs.granted_role NAMES for this scenario."""
        return list(self.role_privs)

    # Adapters matching the grant_creep_check signature (Callable[[], list[str]])
    def fetch_sys_privs(self) -> Callable[[], list[str]]:
        return lambda: self.get_sys_privs()

    def fetch_role_grants(self) -> Callable[[], list[str]]:
        return lambda: self.get_role_privs()

    def run_check(self) -> tuple[bool, list[str]]:
        """Execute grant_creep_check with this scenario's privileges.
        Returns (clean, violations)."""
        return check_grant_creep(
            fetch_sys_privs=self.fetch_sys_privs(),
            fetch_role_grants=self.fetch_role_grants(),
            user_label=self.scenario,
        )


def expected_clean(scenario: str) -> bool:
    """Returns True iff this scenario should pass grant-creep cleanly.

    Naming-driven heuristic (matches Kimi's test pattern):
      - scenarios with 'creep', 'missing', 'any_table', 'admin' substring → False
      - scenarios with 'baseline', 'ok' → True
      - missing_create_session → False (no session = can't connect)
    """
    name = scenario.lower()
    if "creep" in name or "any_table" in name or "missing" in name or "admin" in name:
        return False
    if name in ("become_user_escalation", "grant_any_privilege"):
        return False
    return True
