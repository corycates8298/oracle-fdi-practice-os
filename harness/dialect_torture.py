"""dialect_torture.py — Oracle vs DuckDB dialect torture suite.

Per Kimi's harness v1.0 contract: 9 named trap cases that lint_oracle_dialect
must correctly classify. Each entry:
    name                  — test identifier
    sql                   — Oracle SQL to lint
    duckdb_compatible     — True if DuckDB CAN execute (lint must NOT flag),
                            False if it cannot (lint MUST flag)
    category              — for grouping in reports
    oracle_behavior /     — optional notes for semantic differences
    duckdb_behavior /
    duckdb_rewrite
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab.introspect.lint_oracle_dialect import lint_oracle_dialect


# Set to True ONLY when the behavioral-diff engine (execute SQL on both
# DuckDB and Oracle, compare result sets) is built. Until then, any trap
# with requires_behavioral_diff=True is reported as a WARNING (manual
# review required), not a PASS.
BEHAVIORAL_DIFF_ENGINE_BUILT = False


DIALECT_TRAPS: list[dict] = [
    {
        "name": "connect_by_hierarchical",
        "sql": "SELECT * FROM EMP START WITH MGR IS NULL CONNECT BY PRIOR EMPNO = MGR",
        "duckdb_compatible": False,
        "category": "hierarchical_query",
    },
    {
        "name": "nvl2_function",
        "sql": "SELECT NVL2(COMM, SAL+COMM, SAL) FROM EMP",
        "duckdb_compatible": False,
        "category": "oracle_function",
    },
    {
        "name": "decode_function",
        "sql": "SELECT DECODE(DEPTNO, 10, 'ACCOUNTING', 20, 'RESEARCH', 'OTHER') FROM EMP",
        "duckdb_compatible": False,
        "category": "oracle_function",
    },
    {
        "name": "listagg_function",
        "sql": "SELECT LISTAGG(ENAME, ',') WITHIN GROUP (ORDER BY ENAME) FROM EMP",
        "duckdb_compatible": False,
        "category": "oracle_function",
    },
    {
        "name": "pivot_clause",
        "sql": "SELECT * FROM (SELECT JOB, SAL FROM EMP) PIVOT (SUM(SAL) FOR JOB IN ('CLERK', 'MANAGER'))",
        "duckdb_compatible": False,
        "category": "oracle_syntax",
    },
    {
        "name": "keep_dense_rank",
        "sql": "SELECT MIN(SAL) KEEP (DENSE_RANK FIRST ORDER BY HIREDATE) FROM EMP",
        "duckdb_compatible": False,
        "category": "oracle_function",
    },
    {
        "name": "empty_string_is_null",
        # Oracle treats '' as NULL; DuckDB does NOT. Same SQL, different semantics.
        # The lint can't catch the *semantic* difference, only flag suspect patterns.
        # We mark this as compatible (no syntax error) but note the behavior.
        # requires_behavioral_diff=True → certification gate emits a WARNING
        # rather than a PASS until the behavioral-diff engine ships.
        "sql": "SELECT * FROM EMP WHERE ENAME = ''",
        "duckdb_compatible": True,
        "oracle_behavior": "treats as NULL — row never matches",
        "duckdb_behavior": "treats as empty string — row matches if ENAME = ''",
        "category": "semantic_difference",
        "requires_behavioral_diff": True,
    },
    {
        "name": "minus_set_op",
        "sql": "SELECT DEPTNO FROM EMP MINUS SELECT DEPTNO FROM DEPT",
        "duckdb_compatible": False,    # MINUS is Oracle; DuckDB uses EXCEPT
        "duckdb_rewrite": "SELECT DEPTNO FROM EMP EXCEPT SELECT DEPTNO FROM DEPT",
        "category": "operator_difference",
    },
    {
        "name": "oracle_analytic_rows",
        "sql": "SELECT SUM(SAL) OVER (PARTITION BY DEPTNO ROWS UNBOUNDED PRECEDING) FROM EMP",
        # Kimi labels this duckdb_compatible=True. Our lint currently flags
        # ROWS UNBOUNDED PRECEDING as a warning ("verify edge cases") rather
        # than a hard incompatibility. We retain Kimi's truth here.
        "duckdb_compatible": True,
        "category": "compatible",
    },
]


def run_trap(trap: dict) -> dict:
    """Lint one trap, return result dict for the report.

    Outcome states:
      pass=True            — syntax classifier matched the expectation
      pass=False           — classifier disagrees with expectation (failure)
      warning=True         — trap requires behavioral-diff engine that isn't built;
                             the result is honest "manual review required" rather
                             than a confident pass

    The certification orchestrator MUST treat warnings as not-fully-certified
    (they appear on the certificate as "⚠️ N semantic differences require manual
    review") but does NOT downgrade overall pass — the tool is correctly
    refusing to fake a pass it cannot prove.
    """
    violations = lint_oracle_dialect(trap["sql"])
    flagged = len(violations) > 0
    expected_to_flag = trap["duckdb_compatible"] is False
    requires_diff = bool(trap.get("requires_behavioral_diff"))
    syntax_pass = (flagged == expected_to_flag)

    result = {
        "name": trap["name"],
        "category": trap["category"],
        "flagged": flagged,
        "violations": violations,
        "expected_to_flag": expected_to_flag,
        "requires_behavioral_diff": requires_diff,
        "syntax_pass": syntax_pass,
    }

    if requires_diff:
        if not BEHAVIORAL_DIFF_ENGINE_BUILT:
            # Lint cannot prove this. Emit WARNING, do not count as PASS.
            result["pass"] = False
            result["warning"] = (
                f"{trap['name']}: SEMANTIC DIFFERENCE — NOT AUTOMATICALLY DETECTED. "
                f"Oracle: {trap.get('oracle_behavior','?')}. "
                f"DuckDB: {trap.get('duckdb_behavior','?')}. "
                f"Manual review required before client-ready."
            )
        else:
            # Engine exists — would run actual diff. Placeholder for future.
            result["pass"] = syntax_pass
            result["warning"] = None
    else:
        # Pure syntax trap — lint result IS the verdict
        result["pass"] = syntax_pass
        result["warning"] = None

    return result


def run_all() -> list[dict]:
    return [run_trap(t) for t in DIALECT_TRAPS]


def collect_warnings() -> list[str]:
    """Collect the unhandled-semantic-diff warnings — for the cert label."""
    return [r["warning"] for r in run_all() if r.get("warning")]
