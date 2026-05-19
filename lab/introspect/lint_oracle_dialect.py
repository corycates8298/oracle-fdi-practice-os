"""lint_oracle_dialect.py — Detect Oracle-specific constructs that DuckDB can't run.

Kimi's exact contract:
    ORACLE_ONLY_FUNCTIONS = ['CONNECT BY', 'NVL2', 'DECODE', 'LISTAGG',
                             'PIVOT', 'ROWS UNBOUNDED PRECEDING',
                             'KEEP (DENSE_RANK', 'CUBE', 'ROLLUP']
    def lint_oracle_dialect(sql: str) -> List[str]:
        # Flags Oracle-specific constructs DuckDB cannot execute. Returns violations.

Enforcement: every skill/template SQL that targets the simulator MUST pass
this lint. If a violation appears, the SQL is Oracle-only and the simulator
cannot execute it — caller must either rewrite for DuckDB or mark the
artifact ORACLE_ONLY (deploy-time runs only).
"""

from __future__ import annotations

import re

# Each tuple: (compiled regex, human-readable label, DuckDB-compat suggestion).
# Patterns use word boundaries where possible. Case-insensitive.
_ORACLE_ONLY_PATTERNS: list[tuple[re.Pattern, str, str]] = [
    (re.compile(r"\bCONNECT\s+BY\b", re.IGNORECASE),
     "CONNECT BY", "rewrite as WITH RECURSIVE CTE"),
    (re.compile(r"\bNVL2\s*\(", re.IGNORECASE),
     "NVL2(...)", "rewrite as CASE WHEN x IS NULL THEN y ELSE z END"),
    (re.compile(r"\bNVL\s*\(", re.IGNORECASE),
     "NVL(...)", "rewrite as COALESCE(...)"),
    (re.compile(r"\bDECODE\s*\(", re.IGNORECASE),
     "DECODE(...)", "rewrite as CASE WHEN ... THEN ... END"),
    (re.compile(r"\bLISTAGG\s*\(", re.IGNORECASE),
     "LISTAGG(...)", "DuckDB has STRING_AGG with similar semantics"),
    (re.compile(r"\bPIVOT\s*\(", re.IGNORECASE),
     "PIVOT(...)", "DuckDB supports PIVOT syntax in 0.9+; verify target version"),
    # ROWS UNBOUNDED PRECEDING is ANSI standard — DuckDB supports it natively.
    # Removed from the lint. (Confirmed via Kimi harness dialect_torture: marked
    # duckdb_compatible=True.)
    (re.compile(r"\bKEEP\s*\(\s*DENSE_RANK\b", re.IGNORECASE),
     "KEEP (DENSE_RANK ...)", "DuckDB has no FIRST/LAST aggregate; use window function"),
    (re.compile(r"\bCUBE\s*\(", re.IGNORECASE),
     "CUBE(...)", "DuckDB supports CUBE; double-check NULL handling"),
    (re.compile(r"\bROLLUP\s*\(", re.IGNORECASE),
     "ROLLUP(...)", "DuckDB supports ROLLUP"),
    # Oracle-only built-ins
    (re.compile(r"\bSYSDATE\b", re.IGNORECASE),
     "SYSDATE", "use CURRENT_DATE / CURRENT_TIMESTAMP"),
    (re.compile(r"\bDBMS_RANDOM\b", re.IGNORECASE),
     "DBMS_RANDOM", "DuckDB has random() function"),
    (re.compile(r"\bFROM\s+DUAL\b", re.IGNORECASE),
     "FROM DUAL", "DuckDB allows bare SELECT — drop FROM DUAL"),
    (re.compile(r"\bMINUS\b", re.IGNORECASE),
     "MINUS", "use EXCEPT (ANSI standard, both Oracle and DuckDB accept)"),
    # Oracle-specific data types in DDL
    (re.compile(r"\bVARCHAR2\s*\(", re.IGNORECASE),
     "VARCHAR2(...)", "use VARCHAR(...) for DuckDB-portable DDL"),
    (re.compile(r"\bNUMBER\s*\(", re.IGNORECASE),
     "NUMBER(p,s)", "use DECIMAL(p,s) for DuckDB-portable DDL"),
    (re.compile(r"\bCLOB\b", re.IGNORECASE),
     "CLOB", "use TEXT for DuckDB-portable DDL"),
    # Oracle-specific session / metadata
    (re.compile(r"\bDBMS_METADATA\b", re.IGNORECASE),
     "DBMS_METADATA", "no DuckDB equivalent — skip or stub"),
    (re.compile(r"\bDBMS_OUTPUT\b", re.IGNORECASE),
     "DBMS_OUTPUT", "no DuckDB equivalent"),
    # ── Kimi v1.1 (2026-05-18): high-frequency Oracle-only patterns
    #     that silently pass on Oracle but fail / drift on DuckDB.
    #     Reported as false negatives in real client SQL by Kimi audit.
    (re.compile(r"\bROWNUM\b", re.IGNORECASE),
     "ROWNUM", "use LIMIT / FETCH FIRST or window function row_number()"),
    # LEVEL is a hierarchical-query pseudo-column. \bLEVEL\b will NOT match
    # column names like LEVEL0_NAME / LEVEL1_NAME (underscore is a word char,
    # boundary won't fire). Bare `SELECT level FROM ...` on a user column is
    # the residual false-positive — accepted because real-world Oracle SQL
    # uses LEVEL almost exclusively as the hierarchical pseudo-column.
    (re.compile(r"\bLEVEL\b", re.IGNORECASE),
     "LEVEL", "hierarchical query pseudo-column — rewrite as recursive CTE"),
    (re.compile(r"\bCONNECT_BY_ROOT\b", re.IGNORECASE),
     "CONNECT_BY_ROOT", "hierarchical query function — rewrite as recursive CTE"),
    (re.compile(r"\bSYS_CONNECT_BY_PATH\b", re.IGNORECASE),
     "SYS_CONNECT_BY_PATH", "hierarchical query function — rewrite as recursive CTE"),
    (re.compile(r"\bORA_ROWSCN\b", re.IGNORECASE),
     "ORA_ROWSCN", "Oracle-specific pseudo-column — no DuckDB equivalent"),
    (re.compile(r"\bWIDTH_BUCKET\s*\(", re.IGNORECASE),
     "WIDTH_BUCKET(...)", "DuckDB has width_bucket(); verify arg order before reuse"),
    (re.compile(r"\bRATIO_TO_REPORT\s*\(", re.IGNORECASE),
     "RATIO_TO_REPORT(...)", "use SUM(x) OVER () / SUM(x) OVER (PARTITION BY ...)"),
    # MODEL clause: anchor to the actual clause keywords so we don't false-
    # positive on column/table names containing 'MODEL'. Real Oracle MODEL
    # syntax is "MODEL [PARTITION BY ...] [DIMENSION BY ...] [MEASURES ...]
    # [RULES ...] [IGNORE NAV | KEEP NAV] [RETURN ...]".
    (re.compile(r"\bMODEL\s+(?:PARTITION\s+BY|DIMENSION\s+BY|MEASURES|RULES|IGNORE\s+NAV|KEEP\s+NAV|RETURN\s+(?:ALL|UPDATED))\b",
                re.IGNORECASE),
     "MODEL clause", "spreadsheet-like SQL — no DuckDB equivalent, rewrite in Python/Pandas"),
    (re.compile(r"\bFOR\s+UPDATE\s+OF\b", re.IGNORECASE),
     "FOR UPDATE OF", "DuckDB does not support row-level locking in SELECT"),
    (re.compile(r"\bRETURNING\s+(?:[A-Z_][A-Z0-9_]*\s*,?\s*)+INTO\b", re.IGNORECASE),
     "RETURNING ... INTO", "DML returning clause — DuckDB syntax differs"),
]


def lint_oracle_dialect(sql: str, strip_strings_comments: bool = True) -> list[str]:
    """Return a list of violation descriptions. Empty list = DuckDB-portable.

    Each violation is a one-line string with the location + suggestion.
    """
    if not sql:
        return []

    body = _strip_strings_and_comments(sql) if strip_strings_comments else sql
    violations: list[str] = []
    for rx, label, suggestion in _ORACLE_ONLY_PATTERNS:
        for m in rx.finditer(body):
            line_no = body[:m.start()].count("\n") + 1
            violations.append(f"line {line_no}: {label} — {suggestion}")
    return violations


def assert_duckdb_portable(sql: str) -> None:
    """Raise OracleOnlyDialectError if SQL contains Oracle-only constructs.

    Use at simulator-fixture seed time or before running SQL against DuckDB.
    """
    violations = lint_oracle_dialect(sql)
    if violations:
        raise OracleOnlyDialectError(
            f"SQL contains Oracle-only constructs incompatible with DuckDB:\n"
            + "\n".join(f"  - {v}" for v in violations)
        )


class OracleOnlyDialectError(RuntimeError):
    """Raised when SQL targeting DuckDB contains Oracle-only syntax."""


# ── Internals ──────────────────────────────────────────────────────

# Pre-compile string/comment patterns once.
_STR_LITERAL = re.compile(r"'(?:[^']|'')*'", re.DOTALL)
_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
_LINE_COMMENT = re.compile(r"--[^\n]*", re.DOTALL)


def _strip_strings_and_comments(sql: str) -> str:
    """Remove SQL string literals + comments before scanning.

    Without this, a comment like '-- supports CONNECT BY' would trigger a
    false positive. Replace with spaces (preserves line numbers).
    """
    def _spaces(m: re.Match) -> str:
        # Preserve line count for accurate line numbers in violation msgs
        return re.sub(r"[^\n]", " ", m.group(0))

    out = _BLOCK_COMMENT.sub(_spaces, sql)
    out = _LINE_COMMENT.sub(_spaces, out)
    out = _STR_LITERAL.sub(_spaces, out)
    return out
