"""behavioral_diff.py — Oracle vs DuckDB semantic-difference catalog.

Kimi 2026-05-18 Task 2: the next real technical frontier. There exist Oracle
behaviors that a regex-based lint cannot catch — same SQL, different
*results*. Until we build a real behavioral-diff engine (execute on both
DuckDB and Oracle, compare result sets), every case in BEHAVIORAL_DIFFS
emits a WARNING rather than a confident PASS.

Counts as warning (not failure) so the certificate stays green while making
the gap unmissable. Certificate label becomes:
  FDI-CONFORMANCE CERTIFIED v1.0.0 (WITH N MANUAL-REVIEW WARNINGS)

Each entry:
  name                  identifier
  oracle_sample         Oracle SQL or expression
  duckdb_sample         the same SQL on DuckDB
  oracle_behavior       expected Oracle result
  duckdb_behavior       expected DuckDB result
  workaround            how to write portable SQL that does the same thing on both
  category              grouping (null_semantics / cast / hierarchy / locking / ...)
"""

from __future__ import annotations

# Set True ONLY when the engine ships (run same SQL on both DBs, diff results).
# Until then each case is reported as WARNING. The flag is intentionally
# shared with dialect_torture.BEHAVIORAL_DIFF_ENGINE_BUILT so both modules
# flip in one place.
from harness.dialect_torture import BEHAVIORAL_DIFF_ENGINE_BUILT


# Outcome taxonomy (ChatGPT 2026-05-18 contract):
#
#   BEHAVIORAL_DIFF_ENGINE_BUILT = False  (current state)
#       run_diff() may emit ONLY one of:
#           - WARN              ← the case is known; we cannot prove it
#           - ORACLE_REQUIRED   ← needs a live Oracle to validate
#           - BLOCKER           ← case is unrecoverable, fail the cert
#       run_diff() MUST NOT emit PASS — that would be a fake pass.
#
#   BEHAVIORAL_DIFF_ENGINE_BUILT = True   (future)
#       run_diff() runs the actual SQL on both DBs and may emit:
#           - PASS              ← results match per case-defined equivalence
#           - WARN              ← case-defined "acceptable difference"
#           - BLOCKER           ← results diverge in an unrecoverable way
#           - ORACLE_REQUIRED   ← needs a live Oracle the runner can't reach
#
# The negative control oracle_duckdb_behavioral_warning_suppressed verifies
# that nobody flips the flag to True without actually building the engine
# (i.e. without producing PASS results from real probes).
ALLOWED_OUTCOMES_NO_ENGINE = frozenset({"WARN", "ORACLE_REQUIRED", "BLOCKER"})
ALLOWED_OUTCOMES_WITH_ENGINE = frozenset({"PASS", "WARN", "ORACLE_REQUIRED",
                                          "BLOCKER"})


BEHAVIORAL_DIFFS: list[dict] = [
    {
        "name": "empty_string_is_null",
        "category": "null_semantics",
        "oracle_sample": "SELECT * FROM EMP WHERE ENAME = ''",
        "duckdb_sample": "SELECT * FROM EMP WHERE ENAME = ''",
        "oracle_behavior": "Empty string is treated as NULL. Predicate ENAME='' "
                           "is never true; row never matches.",
        "duckdb_behavior": "Empty string is a distinct value. Rows where "
                           "ENAME='' return as matches.",
        "workaround": "Use COALESCE(ENAME,'') = '' or ENAME IS NULL OR ENAME='' "
                      "depending on which semantics the report needs.",
    },
    {
        "name": "concat_with_null",
        "category": "null_semantics",
        "oracle_sample": "SELECT 'A' || NULL || 'B' FROM DUAL",
        "duckdb_sample": "SELECT 'A' || NULL || 'B'",
        "oracle_behavior": "Returns 'AB'. NULL behaves like '' in CONCAT.",
        "duckdb_behavior": "Returns NULL. NULL propagates through ||.",
        "workaround": "COALESCE every nullable operand: 'A' || COALESCE(x,'') || 'B'.",
    },
    {
        "name": "char_padding",
        "category": "type_cast",
        "oracle_sample": "CAST('ab' AS CHAR(5))",
        "duckdb_sample": "CAST('ab' AS CHAR(5))",
        "oracle_behavior": "Pads with trailing spaces to fixed length 5: 'ab   '.",
        "duckdb_behavior": "DuckDB does not honor CHAR(n) padding (treated as VARCHAR).",
        "workaround": "Use RPAD(x, 5, ' ') for portable fixed-width strings.",
    },
    {
        "name": "number_precision_scale",
        "category": "type_cast",
        "oracle_sample": "CAST(1.234 AS NUMBER(3,1))",
        "duckdb_sample": "CAST(1.234 AS DECIMAL(3,1))",
        "oracle_behavior": "Rounds half-away-from-zero to 1.2.",
        "duckdb_behavior": "DuckDB DECIMAL rounding behavior may differ at the "
                           "half-step; verify edge values.",
        "workaround": "Explicit ROUND(x, 1) before CAST to remove ambiguity.",
    },
    {
        "name": "implicit_string_to_date",
        "category": "type_cast",
        "oracle_sample": "WHERE HIRE_DATE = '2026-01-01'",
        "duckdb_sample": "WHERE HIRE_DATE = '2026-01-01'",
        "oracle_behavior": "Implicit conversion uses NLS_DATE_FORMAT — may succeed "
                           "or raise ORA-01861 depending on session settings.",
        "duckdb_behavior": "Implicit comparison may succeed but DATE vs VARCHAR "
                           "semantics are not session-dependent.",
        "workaround": "Always use TO_DATE('2026-01-01','YYYY-MM-DD') or DATE '2026-01-01'.",
    },
    {
        "name": "date_arithmetic_returns_number",
        "category": "date_arith",
        "oracle_sample": "SELECT SYSDATE - HIRE_DATE FROM EMP",
        "duckdb_sample": "SELECT CURRENT_DATE - HIRE_DATE FROM EMP",
        "oracle_behavior": "Returns a NUMBER of days (fractional).",
        "duckdb_behavior": "Returns an INTERVAL, not a NUMBER.",
        "workaround": "EXTRACT(EPOCH FROM (x - y)) / 86400.0 for portable day count.",
    },
    {
        "name": "quoted_identifier_case",
        "category": "identifier",
        "oracle_sample": 'SELECT "ename" FROM EMP',
        "duckdb_sample": 'SELECT "ename" FROM EMP',
        "oracle_behavior": "Quoted identifiers are case-sensitive — \"ename\" "
                           "must exist exactly as lowercase or query fails.",
        "duckdb_behavior": "Quoted identifiers are case-sensitive — same rule, "
                           "but unquoted identifiers fold to lowercase, not upper.",
        "workaround": "Avoid quoted lowercase identifiers in portable SQL.",
    },
    {
        "name": "rownum_vs_limit",
        "category": "row_limiting",
        "oracle_sample": "SELECT * FROM (SELECT * FROM EMP ORDER BY SAL DESC) "
                          "WHERE ROWNUM <= 5",
        "duckdb_sample": "SELECT * FROM EMP ORDER BY SAL DESC LIMIT 5",
        "oracle_behavior": "ROWNUM is assigned BEFORE ORDER BY in the outer "
                           "scope — must wrap in subquery as shown to get top-N.",
        "duckdb_behavior": "LIMIT applies AFTER ORDER BY naturally.",
        "workaround": "Use FETCH FIRST N ROWS ONLY (12c+) — works in both.",
    },
    {
        "name": "hierarchical_level_pseudocolumn",
        "category": "hierarchy",
        "oracle_sample": "SELECT LEVEL FROM EMP CONNECT BY PRIOR EMPNO = MGR",
        "duckdb_sample": "WITH RECURSIVE r(...) AS (...) SELECT depth FROM r",
        "oracle_behavior": "LEVEL pseudo-column populated automatically during "
                           "CONNECT BY traversal.",
        "duckdb_behavior": "No equivalent — must build recursive CTE and track depth.",
        "workaround": "Recursive CTE that increments a depth column per join.",
    },
    {
        "name": "string_aggregation_order",
        "category": "aggregate",
        "oracle_sample": "LISTAGG(ENAME, ',') WITHIN GROUP (ORDER BY ENAME)",
        "duckdb_sample": "STRING_AGG(ENAME, ',' ORDER BY ENAME)",
        "oracle_behavior": "WITHIN GROUP (ORDER BY ...) is the syntax.",
        "duckdb_behavior": "ORDER BY inside the call is the syntax.",
        "workaround": "Pick one syntax per dialect; lint catches LISTAGG.",
    },
    {
        "name": "for_update_locking",
        "category": "locking",
        "oracle_sample": "SELECT SAL FROM EMP WHERE EMPNO=7369 FOR UPDATE",
        "duckdb_sample": "SELECT SAL FROM EMP WHERE EMPNO=7369",
        "oracle_behavior": "Row-level lock acquired; other sessions block on SAL "
                           "update for same row.",
        "duckdb_behavior": "DuckDB is analytical; no FOR UPDATE row locking. SQL "
                           "may parse but lock is a no-op.",
        "workaround": "Move concurrency-sensitive work to Oracle directly; DuckDB "
                      "is for read replicas.",
    },
]


def run_diff(d: dict) -> dict:
    """Until the engine ships: emit a WARN outcome for every entry.

    Same shape as dialect_torture.run_trap output so the certify orchestrator
    can route both through the same warning-counter.

    Contract (ChatGPT 2026-05-18): when BEHAVIORAL_DIFF_ENGINE_BUILT=False
    this function MUST NOT emit `outcome='PASS'`. That would be a fake pass
    for a behavior we cannot actually verify without the engine.
    """
    result = {
        "name": d["name"],
        "category": d["category"],
        "requires_behavioral_diff": True,
    }
    if not BEHAVIORAL_DIFF_ENGINE_BUILT:
        result["outcome"] = "WARN"
        result["pass"] = False
        result["warning"] = (
            f"{d['name']}: BEHAVIORAL DIFFERENCE — NOT AUTOMATICALLY DETECTED. "
            f"Oracle: {d['oracle_behavior']} "
            f"DuckDB: {d['duckdb_behavior']} "
            f"Workaround: {d['workaround']}"
        )
        assert result["outcome"] in ALLOWED_OUTCOMES_NO_ENGINE, \
            f"no-engine outcome {result['outcome']!r} violates contract"
    else:
        # Future engine would actually execute oracle_sample + duckdb_sample
        # and compare result sets. Until then this branch is unreachable —
        # gated by the test_engine_flag_is_still_false pin in the test
        # suite + the oracle_duckdb_behavioral_warning_suppressed neg control.
        result["outcome"] = "PASS"
        result["pass"] = True
        result["warning"] = None
        assert result["outcome"] in ALLOWED_OUTCOMES_WITH_ENGINE
    return result


def run_all() -> list[dict]:
    return [run_diff(d) for d in BEHAVIORAL_DIFFS]


def collect_warnings() -> list[str]:
    return [r["warning"] for r in run_all() if r.get("warning")]
