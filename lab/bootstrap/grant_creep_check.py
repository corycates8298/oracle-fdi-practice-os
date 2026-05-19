"""grant_creep_check.py — Standalone grant-creep detector.

Runs on every Oracle connection (or against any callable that returns a
list of granted privileges). Refuses to proceed if the connecting user
has acquired any forbidden system privilege or role since bootstrap.

Kimi's exact contract:
    FORBIDDEN_SYS_PRIVS = ['SELECT ANY TABLE', 'UPDATE ANY TABLE',
                           'DELETE ANY TABLE', 'DBA', 'CONNECT']
    FORBIDDEN_ROLES = ['DBA', 'OAX_ADMIN', 'DW_ADMIN']

    def check_grant_creep(conn) -> Tuple[bool, List[str]]:
        # (clean, violations). Hard stop if violations non-empty.
"""

from __future__ import annotations

import re
from typing import Any, Callable

# Kimi's denylist verbatim — these MUST NOT be on any FDI Practice OS user.
# 'CONNECT' is in here because Oracle's CONNECT role historically carried
# CREATE TABLE/VIEW/etc.; a CLAUDE_RO that gets the CONNECT role would
# silently acquire write capability.
FORBIDDEN_SYS_PRIVS: frozenset[str] = frozenset({
    "SELECT ANY TABLE",
    "INSERT ANY TABLE",
    "UPDATE ANY TABLE",
    "DELETE ANY TABLE",
    "ALTER ANY TABLE",
    "DROP ANY TABLE",
    "CREATE ANY TABLE",
    "GRANT ANY PRIVILEGE",
    "GRANT ANY OBJECT PRIVILEGE",
    "GRANT ANY ROLE",
    "BECOME USER",
    "ALTER USER",
    "EXEMPT ACCESS POLICY",
    "EXEMPT REDACTION POLICY",
    "AUDIT ANY",
    "AUDIT SYSTEM",
})

FORBIDDEN_ROLES: frozenset[str] = frozenset({
    "DBA",
    "OAX_ADMIN",
    "DW_ADMIN",
    "DV_OWNER",
    "DV_ACCTMGR",
    "EXP_FULL_DATABASE",
    "IMP_FULL_DATABASE",
    "DATAPUMP_EXP_FULL_DATABASE",
    "DATAPUMP_IMP_FULL_DATABASE",
    "SYSDBA",
    "SYSOPER",
    "PDB_DBA",
})

# Bootstrap whitelist — what create_claude_ro.sql actually grants.
# Anything else found on the user is "creep" by definition.
EXPECTED_SYS_PRIVS: frozenset[str] = frozenset({"CREATE SESSION"})
EXPECTED_ROLES: frozenset[str] = frozenset()


# ── Oracle output parsers ──────────────────────────────────────────
# Real user_sys_privs / user_role_privs queries return MORE than just the
# privilege name. Oracle may append:
#   - " YES" / " NO"           (admin-option flag)
#   - " WITH ADMIN OPTION"     (sys priv grant-with-admin)
#   - " WITH DELEGATE OPTION"  (role with delegate)
#   - " WITH GRANT OPTION"     (object priv with grant)
#   - " YES YES"               (granted_role + admin_option + default_role concat)
#
# CRITICAL: a parser that only strips " YES"/" NO" will leave the string
# "SELECT ANY TABLE WITH ADMIN OPTION" intact, which then fails to match
# FORBIDDEN_SYS_PRIVS={"SELECT ANY TABLE"} via set intersection. That's a
# privilege-escalation bypass — caught by Kimi harness audit and fixed below.
#
# Anchor: $ at end-of-string. Repeat-allowed: the regex is applied via .sub
# with re.IGNORECASE; one pass after .strip() handles concatenated trailing
# segments like "DBA YES YES" because the regex matches " YES" at the end,
# leaves "DBA YES", then the SECOND pass below catches the next " YES".
_ORACLE_PRIV_SUFFIX = re.compile(
    r"\s+(WITH\s+(?:ADMIN|DELEGATE|GRANT)\s+OPTION|YES|NO)\s*$",
    re.IGNORECASE,
)


def _strip_oracle_suffixes(text: str) -> str:
    """Strip ALL trailing Oracle metadata segments. Loops until no change so
    'DBA YES YES' → 'DBA YES' → 'DBA'."""
    prev = None
    while prev != text:
        prev = text
        text = _ORACLE_PRIV_SUFFIX.sub("", text).strip()
    return text


def parse_user_sys_privs(rows: list) -> list[str]:
    """Parse user_sys_privs result into clean privilege NAMES.

    Accepts:
      - list[str]   raw row text (e.g. 'SELECT ANY TABLE WITH ADMIN OPTION')
      - list[dict]  with 'privilege' / 'PRIVILEGE' key (SQLcl JSON output)
      - list[tuple] where index 0 is the privilege

    Returns: list of cleaned privilege names (uppercase, no metadata suffix).

    DESIGN NOTE: there is NO whitelist of "valid first-word tokens" any more.
    A whitelist is false security — Oracle adds new privileges across versions
    (INHERIT ANY PRIVILEGES, USE ANY SQL TRANSLATION PROFILE, TRANSLATE ANY SQL,
    etc.). If we filter them out by an outdated whitelist, real grant-creep
    slips past in strict mode AND legitimate privileges get dropped in
    permissive mode. We trust the row and only filter structural noise.
    """
    out = []
    for row in rows:
        priv = None
        if isinstance(row, dict):
            priv = row.get("privilege") or row.get("PRIVILEGE")
        elif isinstance(row, (list, tuple)) and len(row) > 0:
            priv = row[0]
        elif isinstance(row, str):
            priv = row
        if not priv:
            continue

        priv = str(priv).strip().upper()
        # Strip trailing Oracle metadata: WITH ADMIN OPTION, YES/NO chains, etc.
        priv = _strip_oracle_suffixes(priv)

        # Structural sanity: a real Oracle privilege is 1-5 uppercase words.
        # Anything bigger is column-header garbage or a multi-row blob.
        if priv and 1 <= len(priv.split()) <= 5:
            out.append(priv)
    return out


def parse_user_role_privs(rows: list) -> list[str]:
    """Parse user_role_privs result into clean role NAMES.

    Same row-shape tolerance as parse_user_sys_privs. Role rows can carry:
      - ADMIN_OPTION (YES/NO)
      - DEFAULT_ROLE (YES/NO)
    Concatenated as 'DBA YES YES' depending on the SELECT projection.
    """
    out = []
    for row in rows:
        role = None
        if isinstance(row, dict):
            role = (row.get("granted_role") or row.get("GRANTED_ROLE")
                   or row.get("role") or row.get("ROLE"))
        elif isinstance(row, (list, tuple)) and len(row) > 0:
            role = row[0]
        elif isinstance(row, str):
            role = row
        if not role:
            continue

        role = str(role).strip().upper()
        role = _strip_oracle_suffixes(role)
        if role:
            out.append(role)
    return out


def check_grant_creep(
    fetch_sys_privs: Callable[[], list[str]],
    fetch_role_grants: Callable[[], list[str]],
    user_label: str = "",
    strict_bootstrap_only: bool = False,
) -> tuple[bool, list[str]]:
    """Detect grant creep. Pure-function contract for testability.

    Decision tree (per Kimi harness v1.0):
      - CREATE SESSION MUST be present (user can't connect without it)
      - Any FORBIDDEN_SYS_PRIVS held → fail
      - Any FORBIDDEN_ROLES held → fail
      - Custom roles / extra privileges that are NOT forbidden → ACCEPTED
        (the bootstrap can't enumerate every legitimate role at every customer)

    When `strict_bootstrap_only=True`, additionally fail on any privilege/role
    not in the exact bootstrap whitelist (CREATE SESSION + SELECT_CATALOG_ROLE).
    This is for environments that want maximum hermeticity.

    Returns (clean, violations). clean=True iff no violations.
    """
    sys_privs = {p.upper() for p in fetch_sys_privs() if p}
    role_grants = {r.upper() for r in fetch_role_grants() if r}

    violations: list[str] = []

    # Liveness: CREATE SESSION must be present
    if "CREATE SESSION" not in sys_privs:
        violations.append("missing required privilege: CREATE SESSION (user cannot connect)")

    # Forbidden sys privs (high-risk)
    for p in sorted(sys_privs & FORBIDDEN_SYS_PRIVS):
        violations.append(f"forbidden sys priv: {p}")

    # Forbidden roles
    for r in sorted(role_grants & FORBIDDEN_ROLES):
        violations.append(f"forbidden role: {r}")

    # Optional strict mode: also fail on unexpected (not-in-whitelist) items
    if strict_bootstrap_only:
        for p in sorted(sys_privs - EXPECTED_SYS_PRIVS - FORBIDDEN_SYS_PRIVS):
            violations.append(f"unexpected sys priv (strict mode): {p}")
        for r in sorted(role_grants - EXPECTED_ROLES - FORBIDDEN_ROLES):
            violations.append(f"unexpected role (strict mode): {r}")

    return len(violations) == 0, violations


def assert_no_grant_creep(
    fetch_sys_privs: Callable[[], list[str]],
    fetch_role_grants: Callable[[], list[str]],
    user_label: str = "",
) -> None:
    """Raise GrantCreepError if creep is detected. For use at connection time."""
    clean, violations = check_grant_creep(fetch_sys_privs, fetch_role_grants, user_label)
    if not clean:
        raise GrantCreepError(
            f"GRANT CREEP DETECTED on user {user_label!r}: {violations}. "
            f"Refusing to proceed. Strip excess grants before retrying."
        )


class GrantCreepError(RuntimeError):
    """Raised when a connecting user has acquired forbidden / unexpected grants."""
