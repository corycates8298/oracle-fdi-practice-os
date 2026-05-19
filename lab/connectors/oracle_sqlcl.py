"""oracle_sqlcl.py — Connector to Oracle ADW/FDI via SQLcl subprocess.

Drives a SQLcl session (PEP-style stdin/stdout) and parses the responses.
Used for real Oracle tenants. On dev hosts without SQLcl installed, the
constructor raises and you fall back to DuckDBConnector.

Note: this connector uses SQLcl rather than python-oracledb because Cory's
existing FDI workflow already has SQLcl wired with wallet + login.sql across
5 Tenant Alpha-family tenants + Tenant Bravo 807. Re-using that auth path means no new
secrets handling.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
from pathlib import Path

from .base import (
    Connector, TableMeta, ColumnMeta, ConstraintMeta, IndexMeta,
    GrantMeta, RoleMeta, SubjectAreaMeta,
)

log = logging.getLogger(__name__)


class OracleSqlclConnector(Connector):
    def __init__(self, connect_string: str, tns_admin: str | None = None,
                 sqlcl_path: str | None = None):
        """
        connect_string: e.g. 'CLAUDE_RO/password@oax1111111111_medium'
        tns_admin: path to wallet directory (sets TNS_ADMIN env var for this process)
        sqlcl_path: path to `sql` binary. Defaults to `sql` on PATH.
        """
        self.connect_string = connect_string
        self.tns_admin = tns_admin
        self.sqlcl = sqlcl_path or shutil.which("sql") or shutil.which("sqlcl")
        if not self.sqlcl:
            raise RuntimeError(
                "SQLcl not found on PATH. Install Oracle SQLcl 24.3+ or pass sqlcl_path=...")
        self._env = os.environ.copy()
        if tns_admin:
            self._env["TNS_ADMIN"] = tns_admin
        self._label = f"oracle://{connect_string.rsplit('@', 1)[-1] if '@' in connect_string else 'unknown'}"

        # Proactive wallet expiry check — Oracle ADW wallets carry an expiry on
        # the cwallet.sso file. If we're under 14 days, warn loudly. If expired,
        # refuse to proceed (a partial scan with an expired wallet is the worst
        # possible state).
        if tns_admin:
            self._check_wallet_expiry(Path(tns_admin))

    @property
    def label(self) -> str:
        return self._label

    def verify_sqlcl_install_safety(self) -> dict:
        """Scan the SQLcl install dir for glogin.sql + plug.sql + any other
        auto-loaded file, fail if they contain dangerous statements.

        Dangerous = any of: HOST, ! (shell escape), CONNECT, SPOOL.
        Whitelisted = SET, COLUMN, COLSEP, REMARK, blank lines, --comments.

        Run this at bootstrap, NOT every query. If glogin.sql gets modified,
        re-run verification.
        """
        import re
        sqlcl_root = Path(self.sqlcl).resolve().parent.parent  # …/sqlcl
        # Candidate auto-loaded files (varies by SQLcl version)
        candidates = [
            sqlcl_root / "sql" / "glogin.sql",
            sqlcl_root / "lib" / "glogin.sql",
            sqlcl_root / "bin" / "glogin.sql",
            sqlcl_root / "plug.sql",
        ]
        dangerous_pattern = re.compile(
            r"^\s*(HOST|\!|CONNECT|SPOOL|@@?|GET|SAVE|EDIT|TIMING)\b",
            re.IGNORECASE | re.MULTILINE)
        results = {}
        for c in candidates:
            if not c.exists():
                results[str(c)] = "absent (safe)"
                continue
            content = c.read_text(errors="replace")
            # Strip comments + blank lines
            lines = [l.strip() for l in content.split("\n")
                    if l.strip() and not l.strip().startswith(("--", "REM ", "REMARK"))]
            dangerous = [l for l in lines if dangerous_pattern.search(l)]
            if dangerous:
                results[str(c)] = f"UNSAFE: {dangerous[:3]}"
            else:
                results[str(c)] = f"safe ({len(lines)} non-comment lines)"
        return results

    def check_grant_creep(self, expected_max_sys_privs: int = 2,
                          expected_max_role_grants: int = 1) -> dict:
        """Run on first scan to detect grant creep on the connecting DB user.

        The bootstrap SQL grants exactly: CREATE SESSION + SELECT_CATALOG_ROLE +
        SELECT ANY DICTIONARY = ~2 system privs + 1 role. If a DBA later runs
        `GRANT DBA TO CLAUDE_RO`, sys_privs jumps from 2 to many. We catch that.

        Returns dict with counts; raises RuntimeError if counts exceed expectations.
        Caller decides whether to abort the scan or warn.
        """
        user_part = self.connect_string.split("/")[0].upper() if "/" in self.connect_string else None
        if not user_part:
            return {"warning": "could not parse user from connect string; skip grant-creep check"}
        # Fetch the actual privilege NAMES, not just counts. user_sys_privs
        # contains everything in Oracle's system-privilege catalog including
        # the dangerous ANY-privs: SELECT ANY TABLE, ALTER ANY TABLE, etc.
        # user_role_privs contains role memberships (DBA, RESOURCE, ...).
        sys_rows = self._run_query(
            f"SELECT privilege FROM user_sys_privs WHERE grantee = '{user_part}' ORDER BY privilege"
        )
        role_rows = self._run_query(
            f"SELECT granted_role FROM user_role_privs WHERE username = '{user_part}' ORDER BY granted_role"
        )
        sys_privs = sorted({r["privilege"] for r in sys_rows if r.get("privilege")})
        role_grants = sorted({r["granted_role"] for r in role_rows if r.get("granted_role")})

        # Explicit high-risk privilege denylist — any of these MUST trigger a
        # refusal regardless of count.
        HIGH_RISK_SYS_PRIVS = {
            "SELECT ANY TABLE", "INSERT ANY TABLE", "UPDATE ANY TABLE",
            "DELETE ANY TABLE", "ALTER ANY TABLE", "DROP ANY TABLE",
            "CREATE ANY TABLE", "SELECT ANY DICTIONARY",     # noqa: tolerated for FDI scanner
            "GRANT ANY OBJECT PRIVILEGE", "GRANT ANY PRIVILEGE",
            "BECOME USER", "ALTER USER", "EXEMPT ACCESS POLICY",
            "EXEMPT REDACTION POLICY", "AUDIT ANY",
        }
        HIGH_RISK_ROLES = {"DBA", "DV_OWNER", "DV_ACCTMGR", "EXP_FULL_DATABASE",
                          "IMP_FULL_DATABASE", "DATAPUMP_EXP_FULL_DATABASE",
                          "DATAPUMP_IMP_FULL_DATABASE", "SYSDBA", "SYSOPER"}
        # Whitelist what the bootstrap grants — anything else is "creep"
        BOOTSTRAP_SYS_PRIVS = {"CREATE SESSION", "SELECT ANY DICTIONARY"}
        BOOTSTRAP_ROLES = {"SELECT_CATALOG_ROLE"}

        unexpected_sys = set(sys_privs) - BOOTSTRAP_SYS_PRIVS
        unexpected_roles = set(role_grants) - BOOTSTRAP_ROLES
        high_risk_present = (set(sys_privs) & HIGH_RISK_SYS_PRIVS) - BOOTSTRAP_SYS_PRIVS

        result = {
            "user": user_part,
            "sys_privs": sys_privs,
            "role_grants": role_grants,
            "unexpected_sys": sorted(unexpected_sys),
            "unexpected_roles": sorted(unexpected_roles),
            "high_risk_present": sorted(high_risk_present),
        }
        if high_risk_present:
            raise RuntimeError(
                f"HIGH-RISK PRIVILEGE GRANTED to {user_part}: {sorted(high_risk_present)}. "
                f"This connector REFUSES to scan from a user that holds ANY-table or "
                f"GRANT ANY privileges. Strip the excess grants before retrying."
            )
        if len(sys_privs) > expected_max_sys_privs:
            raise RuntimeError(
                f"GRANT CREEP: {user_part} has {len(sys_privs)} sys privs "
                f"(expected ≤{expected_max_sys_privs}). Present: {sys_privs}. "
                f"Unexpected (vs bootstrap baseline): {sorted(unexpected_sys)}."
            )
        if len(role_grants) > expected_max_role_grants:
            raise RuntimeError(
                f"GRANT CREEP: {user_part} has {len(role_grants)} role grants "
                f"(expected ≤{expected_max_role_grants}). Present: {role_grants}. "
                f"Unexpected: {sorted(unexpected_roles)}."
            )
        return result

    def _check_wallet_expiry(self, wallet_dir: Path) -> None:
        """Inspect the wallet directory for expiry signals + warn / refuse.

        Modern ADW wallets (cwallet.sso) carry an issuer-managed expiry. Without
        an Oracle-supplied parser, the most reliable proxy is the file's mtime
        — Oracle re-issues wallets when they expire, so mtime correlates with
        validity. ADW wallets are typically valid for 365 days from download.

        Behavior:
          - File age > 365 days: refuse (RuntimeError)
          - File age > 351 days (≤14 days to expiry): emit WARNING
          - File age ≤ 351 days: silent OK
        """
        import datetime
        cwallet = wallet_dir / "cwallet.sso"
        if not cwallet.exists():
            log.warning(f"wallet directory has no cwallet.sso: {wallet_dir}")
            return
        mtime = datetime.datetime.fromtimestamp(cwallet.stat().st_mtime)
        age_days = (datetime.datetime.now() - mtime).days
        if age_days > 365:
            raise RuntimeError(
                f"wallet expired ({age_days} days old > 365). Re-download from OCI Console "
                f"before scanning. Path: {cwallet}"
            )
        if age_days > 351:
            log.warning(
                f"WALLET EXPIRES SOON: cwallet.sso is {age_days}/365 days old "
                f"(~{365-age_days} days to expiry). Rotate now to avoid scan failure."
            )

    def _run_query(self, sql: str, json_output: bool = True) -> list[dict] | str:
        """Execute SQL via SQLcl, return parsed JSON (or raw text)."""
        # SQLcl's "set sqlformat json" outputs queryable JSON
        # Hermetic prologue — three-layer defense against ambient login state.
        #
        # Threat model: SQLcl on startup auto-runs (1) glogin.sql in the SQLcl
        # install dir, (2) login.sql in $SQLPATH, (3) login.sql in cwd. A
        # consultant's personal login.sql or a compromised glogin.sql can
        # execute `host`, `spool`, or `connect` commands BEFORE my prologue
        # runs — invalidating any later `set` calls.
        #
        # Layer 1 (env-strip): pre-clear SQLPATH + ORACLE_PATH so $SQLPATH
        #                      lookup of login.sql returns nothing.
        # Layer 2 (clean cwd): subprocess runs from /tmp (or any dir without
        #                      a login.sql) so cwd-local login.sql never loads.
        # Layer 3 (prologue):  immediately neutralize anything glogin.sql may
        #                      have done that we can reverse via SET.
        #
        # Honest residual gap: a malicious glogin.sql executing `host rm -rf ~`
        # before line 1 of our SQL is still a valid execution — `host` cannot
        # be disabled after-the-fact. Bootstrap MUST verify glogin.sql is
        # empty or contains only whitelisted SET statements; see
        # `verify_sqlcl_install_safety()` below.
        env = dict(self._env)
        env["SQLPATH"] = ""
        env["ORACLE_PATH"] = ""

        prologue = [
            "set sqlpath ''",                    # belt-and-braces
            "set termout off",
            "set echo off",
            "set serveroutput off",
            "set timing off",
            "set autocommit off",
            "set heading off",
            "set feedback off",
            "set pagesize 0",
            "set linesize 32767",
            "set trimspool on",
            "set numformat 999999999999.9999",
            "set null \"\"",
            "set termout on",
        ]
        if json_output:
            prologue.append("set sqlformat json-formatted")
        full = "\n".join(prologue) + "\n" + sql + "\nexit;\n"

        # Layer 2: clean cwd
        import tempfile
        with tempfile.TemporaryDirectory() as clean_cwd:
            proc = subprocess.run(
                [self.sqlcl, "-S", self.connect_string],
                input=full, capture_output=True, text=True,
                env=env, cwd=clean_cwd, timeout=120,
            )
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
        if proc.returncode != 0:
            log.warning(f"SQLcl exited {proc.returncode}: {stderr[:400]}")

        if not json_output:
            return stdout

        # SQLcl json-formatted output wraps the result in {"results": [...]}
        # The actual JSON starts after the connect banner; search for the JSON object
        match = re.search(r'\{[\s\S]*\}', stdout)
        if not match:
            return []
        try:
            data = json.loads(match.group(0))
        except json.JSONDecodeError as e:
            log.warning(f"Could not parse SQLcl JSON: {e}; raw: {stdout[:300]}")
            return []

        # Format: { "results": [ {"columns": [...], "items": [{col1: val1, ...}, ...]} ] }
        results = data.get("results", [])
        if not results:
            return []
        return results[0].get("items", [])

    def schemas(self) -> list[str]:
        rows = self._run_query("""
            SELECT username AS schema_name FROM all_users ORDER BY username;
        """)
        return [r["schema_name"] for r in rows]

    def tables(self, schema: str | None = None) -> list[TableMeta]:
        schema = schema or self._default_schema()
        rows = self._run_query(f"""
            SELECT object_name, object_type, last_ddl_time
            FROM all_objects
            WHERE owner = '{schema.upper()}'
              AND object_type IN ('TABLE', 'VIEW', 'MATERIALIZED VIEW')
            ORDER BY object_name;
        """)
        tables = []
        for r in rows:
            name = r["object_name"]
            kind = r["object_type"]
            tables.append(TableMeta(
                schema=schema.upper(),
                name=name,
                kind=kind,
                columns=self._columns(schema, name),
                constraints=self._constraints(schema, name),
                indexes=self._indexes(schema, name),
                last_ddl_time=r.get("last_ddl_time"),
            ))
        return tables

    def _columns(self, schema: str, table: str) -> list[ColumnMeta]:
        rows = self._run_query(f"""
            SELECT column_name, data_type, data_length, data_precision, data_scale,
                   nullable, data_default, column_id
            FROM all_tab_columns
            WHERE owner = '{schema.upper()}' AND table_name = '{table}'
            ORDER BY column_id;
        """)
        cols = []
        for r in rows:
            dt = r["data_type"]
            if dt in ("VARCHAR2", "CHAR", "RAW") and r.get("data_length"):
                dt = f"{dt}({r['data_length']})"
            elif dt == "NUMBER" and r.get("data_precision"):
                prec = r["data_precision"]
                scale = r.get("data_scale") or 0
                dt = f"NUMBER({prec},{scale})" if scale else f"NUMBER({prec})"
            cols.append(ColumnMeta(
                name=r["column_name"],
                data_type=dt,
                nullable=(r["nullable"] == "Y"),
                default=r.get("data_default"),
                position=int(r["column_id"]),
                is_custom_x_prefix=r["column_name"].startswith("X_"),
            ))
        return cols

    def _constraints(self, schema: str, table: str) -> list[ConstraintMeta]:
        # Aggregate constraint columns
        rows = self._run_query(f"""
            SELECT c.constraint_name, c.constraint_type, c.status, c.validated,
                   c.r_constraint_name,
                   LISTAGG(cc.column_name, ',') WITHIN GROUP (ORDER BY cc.position) AS cols
            FROM all_constraints c
            JOIN all_cons_columns cc
              ON cc.constraint_name = c.constraint_name
             AND cc.owner = c.owner
            WHERE c.owner = '{schema.upper()}' AND c.table_name = '{table}'
            GROUP BY c.constraint_name, c.constraint_type, c.status, c.validated, c.r_constraint_name;
        """)
        kind_map = {"P": "PRIMARY KEY", "U": "UNIQUE", "R": "FOREIGN KEY",
                    "C": "CHECK", "RELY": "RELY"}
        return [
            ConstraintMeta(
                name=r["constraint_name"],
                kind=kind_map.get(r["constraint_type"], r["constraint_type"]),
                table_name=table,
                columns=(r.get("cols") or "").split(","),
                status=r.get("status") or "ENABLED",
                validated=(r.get("validated") == "VALIDATED"),
            )
            for r in rows
        ]

    def _indexes(self, schema: str, table: str) -> list[IndexMeta]:
        rows = self._run_query(f"""
            SELECT i.index_name, i.uniqueness,
                   LISTAGG(ic.column_name, ',') WITHIN GROUP (ORDER BY ic.column_position) AS cols
            FROM all_indexes i
            JOIN all_ind_columns ic ON ic.index_name = i.index_name AND ic.index_owner = i.owner
            WHERE i.owner = '{schema.upper()}' AND i.table_name = '{table}'
            GROUP BY i.index_name, i.uniqueness;
        """)
        return [
            IndexMeta(
                name=r["index_name"],
                table_name=table,
                is_unique=(r["uniqueness"] == "UNIQUE"),
                columns=(r.get("cols") or "").split(","),
            )
            for r in rows
        ]

    def grants(self, schema: str | None = None) -> list[GrantMeta]:
        schema = schema or self._default_schema()
        rows = self._run_query(f"""
            SELECT grantee, owner AS object_schema, table_name AS object_name,
                   privilege, grantable, grantor
            FROM all_tab_privs
            WHERE owner = '{schema.upper()}'
            ORDER BY grantee, table_name, privilege;
        """)
        return [
            GrantMeta(
                grantee=r["grantee"],
                object_schema=r["object_schema"],
                object_name=r["object_name"],
                privilege=r["privilege"],
                grantable=(r.get("grantable") == "YES"),
                grantor=r.get("grantor"),
            )
            for r in rows
        ]

    def roles(self) -> list[RoleMeta]:
        rows = self._run_query("""
            SELECT role, oracle_maintained FROM dba_roles ORDER BY role;
        """)
        return [
            RoleMeta(name=r["role"], is_oracle_default=(r.get("oracle_maintained") == "Y"))
            for r in rows
        ]

    def execute_select(self, sql: str, params: tuple | None = None) -> list[tuple]:
        # Note: SQLcl param binding via subprocess is awkward; bake values into SQL on caller side
        if params:
            raise NotImplementedError("Bind params not supported in SQLcl mode — bake values into SQL.")
        rows = self._run_query(sql)
        # Best-effort tuple-ize
        if not rows:
            return []
        keys = list(rows[0].keys())
        return [tuple(r.get(k) for k in keys) for r in rows]

    def render_create_ddl(self, table: TableMeta) -> str:
        """Use Oracle DBMS_METADATA to get the authoritative DDL."""
        out = self._run_query(f"""
            SELECT DBMS_METADATA.GET_DDL('{table.kind}', '{table.name}', '{table.schema}') AS ddl
            FROM dual;
        """, json_output=True)
        if not out:
            return f"-- DBMS_METADATA returned nothing for {table.schema}.{table.name}"
        return out[0].get("ddl", "")

    def _default_schema(self) -> str:
        # The user part of the connect string
        user_part = self.connect_string.split("/")[0] if "/" in self.connect_string else "OAX_USER"
        return user_part.upper()
