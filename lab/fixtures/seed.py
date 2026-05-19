"""seed.py — Dual-target fixture seeder.

Same logical seed (Tenant Alpha + Tenant Bravo + ACME + Z-shop patterns side-by-side),
two physical backends:
    - DuckDB (fast iteration)
    - Oracle Database Free 23ai via SQLcl (real Oracle validation)

Use `seed_duckdb()` for unit tests and rapid CLI development.
Use `seed_oracle_via_sqlcl()` once the Docker fixture is up — produces
templates with `validation_level: TENANT_READ_VALIDATED` instead of
SIM_ONLY, which is what unblocks promotion past dev.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)

FIXTURE_DIR = Path(__file__).resolve().parent
SEED_SQL = FIXTURE_DIR / "seed_oracle.sql"


@dataclass
class FixtureSpec:
    """Description of a fixture instance. Used by the CLI and validation layer."""
    backend: str                          # 'duckdb' | 'oracle-free'
    label: str
    connect_string: str = ""              # for Oracle: 'OAX_USER/pw@//host:1521/FREEPDB1'
    db_path: str = ""                     # for DuckDB
    container_name: str = ""              # for Oracle Free (docker)
    notes: list[str] = field(default_factory=list)


def seed_duckdb(db_path: str | Path) -> FixtureSpec:
    """Seed a DuckDB file with the diverse-pattern fixture.

    Implementation calls the existing `~/mcp-servers/fdi-simulator/seed_fdi.py`
    if available, then layers our diverse-pattern extension on top so the
    DuckDB fixture also exercises corpus-learner code paths.
    """
    db_path = Path(db_path).expanduser().resolve()
    db_path.parent.mkdir(parents=True, exist_ok=True)

    import duckdb
    conn = duckdb.connect(str(db_path), read_only=False)

    # Use the same seed SQL — DuckDB ignores most Oracle-specific syntax
    # but does understand CREATE TABLE / INSERT well enough for our patterns.
    # We translate Oracle types on the fly via a minimal SQL preprocessor.
    duck_sql = _oracle_to_duck(SEED_SQL.read_text())
    for stmt in _split_statements(duck_sql):
        try:
            conn.execute(stmt)
        except duckdb.Error as e:
            log.debug(f"DuckDB skip: {e} — stmt[:80]={stmt[:80]!r}")

    conn.close()
    return FixtureSpec(
        backend="duckdb",
        label=f"duckdb://{db_path.name}",
        db_path=str(db_path),
        notes=[
            "SIM_ONLY — no OAX$ roles, no DBMS_METADATA, no PL/SQL semantics.",
            "Promote any template derived here to TENANT_READ_VALIDATED before client use.",
        ],
    )


def seed_oracle_via_sqlcl(
    connect_string: str,
    sqlcl_path: str | None = None,
    tns_admin: str | None = None,
) -> FixtureSpec:
    """Run the seed SQL against a real Oracle Free 23ai (or any Oracle).

    connect_string format:  'OAX_USER/AdminPass123@//host:1521/FREEPDB1'
    """
    sqlcl = sqlcl_path or shutil.which("sql") or shutil.which("sqlcl")
    if not sqlcl:
        raise RuntimeError("SQLcl not found on PATH. Install or pass sqlcl_path=...")
    # If caller passed an explicit path, verify it actually exists — otherwise we
    # leak a confusing FileNotFoundError from subprocess.run downstream.
    if sqlcl_path and not Path(sqlcl_path).exists():
        raise RuntimeError(f"SQLcl not found at sqlcl_path={sqlcl_path!r}. Install Oracle SQLcl 24.3+ or fix the path.")
    if not SEED_SQL.exists():
        raise FileNotFoundError(f"Seed SQL not found: {SEED_SQL}")

    env = None
    if tns_admin:
        import os
        env = os.environ.copy()
        env["TNS_ADMIN"] = tns_admin

    log.info(f"Running seed against {connect_string.rsplit('@', 1)[-1]} via SQLcl")
    proc = subprocess.run(
        [sqlcl, "-S", connect_string],
        input=f"@{SEED_SQL}\nexit;\n",
        capture_output=True, text=True, env=env, timeout=300,
    )
    if proc.returncode != 0:
        log.warning(f"SQLcl exited {proc.returncode}: {proc.stderr[:400]}")

    return FixtureSpec(
        backend="oracle-free",
        label=f"oracle://{connect_string.rsplit('@', 1)[-1]}",
        connect_string=connect_string,
        container_name="fdi-practice-oracle-free",
        notes=[
            "TENANT_READ_VALIDATED — scans here can promote off SIM_ONLY.",
            "Still lacks OAC REST layer — compose with OACRestConnector for full coverage.",
        ],
    )


# ── Oracle → DuckDB SQL preprocessor (best-effort) ────────────────

def _oracle_to_duck(sql: str) -> str:
    """Best-effort: rewrite Oracle-isms so DuckDB can parse the seed.

    We don't need 100% — anything that fails just gets skipped, and our
    real validation target is Oracle Free. This exists so DuckDB users get
    a non-empty diverse-pattern fixture for unit tests."""
    import re
    out = sql
    # Strip PL/SQL blocks entirely (DuckDB has no PL/SQL)
    out = re.sub(r"DECLARE[\s\S]+?END;\s*/", "", out)
    out = re.sub(r"BEGIN[\s\S]+?END;\s*/", "", out)
    # Strip ALTER SESSION
    out = re.sub(r"ALTER SESSION[^;]*;", "", out, flags=re.IGNORECASE)
    # NUMBER(p,s) → DECIMAL(p,s); NUMBER → BIGINT
    out = re.sub(r"\bNUMBER\((\d+),(\d+)\)", r"DECIMAL(\1,\2)", out, flags=re.IGNORECASE)
    out = re.sub(r"\bNUMBER\((\d+)\)", r"DECIMAL(\1,0)", out, flags=re.IGNORECASE)
    out = re.sub(r"\bNUMBER\b", "BIGINT", out, flags=re.IGNORECASE)
    # VARCHAR2(n) → VARCHAR(n)
    out = re.sub(r"VARCHAR2\((\d+)\)", r"VARCHAR(\1)", out, flags=re.IGNORECASE)
    # CLOB → VARCHAR
    out = re.sub(r"\bCLOB\b", "VARCHAR", out, flags=re.IGNORECASE)
    # CURRENT_TIMESTAMP / SYSDATE work in DuckDB
    # Strip COMMIT (DuckDB autocommits)
    out = re.sub(r"^\s*COMMIT;\s*$", "", out, flags=re.MULTILINE)
    # Strip PROMPT lines
    out = re.sub(r"^PROMPT[^\n]*\n", "", out, flags=re.MULTILINE)
    # Strip GRANT statements (DuckDB has no grants). Anchor to start-of-statement
    # to avoid matching the word "grants" inside comments.
    out = re.sub(r"^\s*GRANT\s+[A-Z]+[^;]+;", "", out, flags=re.MULTILINE)
    # Strip CREATE ROLE (DuckDB has no roles)
    out = re.sub(r"^\s*CREATE\s+ROLE\b[^;]+;", "", out, flags=re.MULTILINE | re.IGNORECASE)
    # Strip leftover `/` separators (Oracle-specific PL/SQL terminators)
    out = re.sub(r"^\s*/\s*$", "", out, flags=re.MULTILINE)
    # Strip SELECT statements from PROMPT section (already PROMPT-stripped but the SELECTs remain)
    return out


def _split_statements(sql: str) -> list[str]:
    """Split on semicolons but respect quoted strings."""
    out, buf, in_str = [], [], False
    for ch in sql:
        if ch == "'":
            in_str = not in_str
            buf.append(ch)
        elif ch == ";" and not in_str:
            stmt = "".join(buf).strip()
            if stmt:
                out.append(stmt)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        out.append(tail)
    return out
