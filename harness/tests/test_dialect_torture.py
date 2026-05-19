"""Tests for harness/dialect_torture.py — all 9 DIALECT_TRAPS correctly classified."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest
from harness.dialect_torture import DIALECT_TRAPS, run_trap, run_all


@pytest.mark.parametrize("trap", DIALECT_TRAPS, ids=[t["name"] for t in DIALECT_TRAPS])
def test_dialect_trap(trap):
    result = run_trap(trap)
    # A trap "passes" the test if either:
    #   - pass=True (lint correctly classified), OR
    #   - warning is emitted (honest "manual review required" for semantic
    #     differences a regex linter genuinely cannot catch)
    # Failure case: lint disagrees with expectation AND no warning escape hatch.
    assert result["pass"] or result.get("warning"), (
        f"{trap['name']}: expected flagged={result['expected_to_flag']}, "
        f"got flagged={result['flagged']}; violations={result['violations']}"
    )


def test_empty_string_emits_warning_not_silent_pass():
    """Kimi's specific concern: '' = NULL semantic must NOT be silently passed."""
    from harness.dialect_torture import collect_warnings
    warnings = collect_warnings()
    assert any("empty_string_is_null" in w for w in warnings), (
        f"empty_string_is_null must emit a warning until the behavioral-diff "
        f"engine ships. Got warnings: {warnings}"
    )


def test_syntax_trap_pure_pass_no_warning():
    """CONNECT BY is a pure syntax case — must pass without warning."""
    connect_by = next(t for t in DIALECT_TRAPS if t["name"] == "connect_by_hierarchical")
    r = run_trap(connect_by)
    assert r["pass"] is True
    assert r.get("warning") is None


def test_connect_by_always_flagged():
    """The canonical Oracle-only construct must be flagged."""
    from lab.introspect.lint_oracle_dialect import lint_oracle_dialect
    sql = "SELECT * FROM EMP START WITH MGR IS NULL CONNECT BY PRIOR EMPNO = MGR"
    violations = lint_oracle_dialect(sql)
    assert any("CONNECT BY" in v for v in violations)


def test_ansi_compatible_sql_not_flagged():
    """Pure ANSI SQL must produce zero violations."""
    from lab.introspect.lint_oracle_dialect import lint_oracle_dialect
    sql = """
    SELECT customer_id, COALESCE(name, 'anon') AS display_name,
           SUM(amount) OVER (PARTITION BY region ORDER BY date
                             ROWS UNBOUNDED PRECEDING) AS running_total
    FROM customer
    WHERE active = 1;
    """
    violations = lint_oracle_dialect(sql)
    assert violations == [], f"clean ANSI flagged: {violations}"


def test_all_9_traps_in_suite():
    """Verify all 9 named traps from Kimi's spec are present."""
    expected_names = {
        "connect_by_hierarchical", "nvl2_function", "decode_function",
        "listagg_function", "pivot_clause", "keep_dense_rank",
        "empty_string_is_null", "minus_set_op", "oracle_analytic_rows",
    }
    actual_names = {t["name"] for t in DIALECT_TRAPS}
    assert expected_names <= actual_names, \
        f"missing traps: {expected_names - actual_names}"


def test_run_all_returns_per_trap_results():
    results = run_all()
    assert len(results) == len(DIALECT_TRAPS)
    for r in results:
        assert "name" in r and "pass" in r and "flagged" in r


# ── Kimi v1.1 (2026-05-18): 10 high-frequency Oracle-only patterns ───
# These are residual false-negatives Kimi found in real client SQL that
# silently passed the v1.0 lint. None blocked certification; all required
# to keep client-facing SQL honest about DuckDB portability.

@pytest.mark.parametrize("sql,label", [
    ("SELECT * FROM EMP WHERE ROWNUM <= 10", "ROWNUM"),
    ("SELECT LEVEL, ENAME FROM EMP CONNECT BY MGR = PRIOR EMPNO", "LEVEL"),
    ("SELECT CONNECT_BY_ROOT ENAME FROM EMP CONNECT BY PRIOR EMPNO = MGR", "CONNECT_BY_ROOT"),
    ("SELECT SYS_CONNECT_BY_PATH(ENAME, '/') FROM EMP", "SYS_CONNECT_BY_PATH"),
    ("SELECT ORA_ROWSCN, EMPNO FROM EMP", "ORA_ROWSCN"),
    ("SELECT WIDTH_BUCKET(SAL, 0, 10000, 10) FROM EMP", "WIDTH_BUCKET"),
    ("SELECT DEPTNO, RATIO_TO_REPORT(SAL) OVER () FROM EMP", "RATIO_TO_REPORT"),
    ("SELECT * FROM SALES MODEL DIMENSION BY (PRODUCT, YEAR) MEASURES (REVENUE) RULES (REVENUE['X', 2024] = 100)", "MODEL clause"),
    ("SELECT * FROM EMP FOR UPDATE OF SAL", "FOR UPDATE OF"),
    ("INSERT INTO LOG(MSG) VALUES ('x') RETURNING ID INTO :n", "RETURNING ... INTO"),
])
def test_kimi_v11_oracle_only_patterns_flagged(sql, label):
    """Every pattern Kimi v1.1 added must be flagged on a realistic Oracle snippet."""
    from lab.introspect.lint_oracle_dialect import lint_oracle_dialect
    violations = lint_oracle_dialect(sql)
    assert any(label in v for v in violations), (
        f"{label} not flagged on SQL: {sql!r}\nviolations: {violations}"
    )


def test_level0_column_not_false_flagged():
    """Regression: hierarchy tables use LEVEL0_NAME / LEVEL1_NAME columns.
    The \\bLEVEL\\b boundary must NOT match these (underscore is a word char,
    so \\b doesn't fire between LEVEL and _NAME)."""
    from lab.introspect.lint_oracle_dialect import lint_oracle_dialect
    sql = "SELECT LEVEL0_NAME, LEVEL1_NAME, LEVEL2_NAME FROM HIERARCHY_F"
    violations = lint_oracle_dialect(sql)
    # No LEVEL violation (LEVEL0_NAME etc. are user columns, not the pseudo-col)
    assert not any("LEVEL" == v.split(" — ")[0].split(": ")[-1] for v in violations), \
        f"LEVEL pseudo-col falsely matched column names: {violations}"


def test_model_clause_strict_anchor():
    """MODEL pattern must require the actual clause structure to avoid
    matching column / table names containing the word 'MODEL'."""
    from lab.introspect.lint_oracle_dialect import lint_oracle_dialect
    # Column named MODEL → should NOT be flagged
    benign = "SELECT MODEL, YEAR FROM CARS WHERE MODEL = 'Tesla'"
    violations = lint_oracle_dialect(benign)
    assert not any("MODEL clause" in v for v in violations), \
        f"MODEL column name falsely flagged as MODEL clause: {violations}"
    # Table prefix ML_MODEL_ → should NOT be flagged
    benign2 = "SELECT * FROM ML_MODEL_FEATURES WHERE MODEL_ID = 1"
    violations2 = lint_oracle_dialect(benign2)
    assert not any("MODEL clause" in v for v in violations2), \
        f"ML_MODEL_FEATURES table falsely flagged: {violations2}"


def test_returning_into_only_matches_with_target_list():
    """RETURNING INTO requires a returning target list between RETURNING and
    INTO — bare 'RETURNING INTO' would be invalid Oracle anyway."""
    from lab.introspect.lint_oracle_dialect import lint_oracle_dialect
    sql = "INSERT INTO LOG(MSG) VALUES('x') RETURNING ID, TS INTO :a, :b"
    violations = lint_oracle_dialect(sql)
    assert any("RETURNING ... INTO" in v for v in violations)


def test_v11_patterns_dont_break_clean_ansi():
    """The v1.1 additions must not regress the canonical ANSI clean-pass test."""
    from lab.introspect.lint_oracle_dialect import lint_oracle_dialect
    sql = """
    SELECT customer_id, COALESCE(name, 'anon') AS display_name,
           SUM(amount) OVER (PARTITION BY region ORDER BY date
                             ROWS UNBOUNDED PRECEDING) AS running_total
    FROM customer
    WHERE active = 1;
    """
    violations = lint_oracle_dialect(sql)
    assert violations == [], f"clean ANSI flagged by v1.1 lint: {violations}"
