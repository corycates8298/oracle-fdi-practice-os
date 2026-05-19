"""Simulator #7 — Oracle dialect detection.

Verifies lint_oracle_dialect catches every Oracle-only construct that
would silently fail (or produce different results) on DuckDB.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest
from lab.introspect.lint_oracle_dialect import (
    lint_oracle_dialect, assert_duckdb_portable, OracleOnlyDialectError,
)


def test_connect_by_flagged():
    """Kimi's key example: CONNECT BY must be flagged."""
    sql = "SELECT id, parent_id FROM tbl CONNECT BY PRIOR id = parent_id"
    violations = lint_oracle_dialect(sql)
    assert any("CONNECT BY" in v for v in violations), f"missed CONNECT BY: {violations}"


def test_nvl_flagged():
    sql = "SELECT NVL(name, 'unknown') FROM tbl"
    assert any("NVL" in v for v in lint_oracle_dialect(sql))


def test_nvl2_flagged():
    sql = "SELECT NVL2(x, 'has-value', 'null') FROM tbl"
    assert any("NVL2" in v for v in lint_oracle_dialect(sql))


def test_decode_flagged():
    sql = "SELECT DECODE(id, 1, 'one', 'other') FROM tbl"
    assert any("DECODE" in v for v in lint_oracle_dialect(sql))


def test_listagg_flagged():
    sql = "SELECT LISTAGG(name, ',') WITHIN GROUP (ORDER BY id) FROM tbl"
    assert any("LISTAGG" in v for v in lint_oracle_dialect(sql))


def test_sysdate_flagged():
    sql = "SELECT SYSDATE FROM dual"
    violations = lint_oracle_dialect(sql)
    assert any("SYSDATE" in v for v in violations)
    assert any("FROM DUAL" in v for v in violations)


def test_varchar2_flagged():
    sql = "CREATE TABLE foo (name VARCHAR2(100), id NUMBER(19,0))"
    violations = lint_oracle_dialect(sql)
    assert any("VARCHAR2" in v for v in violations)
    assert any("NUMBER" in v for v in violations)


def test_minus_flagged():
    sql = "SELECT id FROM a MINUS SELECT id FROM b"
    assert any("MINUS" in v for v in lint_oracle_dialect(sql))


def test_clean_sql_passes():
    """ANSI-standard SQL must produce zero violations."""
    sql = """
    CREATE TABLE customer (
        customer_id INTEGER NOT NULL PRIMARY KEY,
        name VARCHAR(100),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    SELECT customer_id, COALESCE(name, 'anon') FROM customer
     WHERE created_at > CURRENT_DATE - INTERVAL '7' DAY;
    """
    violations = lint_oracle_dialect(sql)
    assert violations == [], f"clean SQL produced false positives: {violations}"


def test_oracle_keyword_in_string_literal_ignored():
    """A string literal containing 'CONNECT BY' must NOT trigger."""
    sql = "INSERT INTO log (msg) VALUES ('We do not use CONNECT BY anymore')"
    violations = lint_oracle_dialect(sql)
    # The INSERT itself is portable. The 'CONNECT BY' in the string literal
    # must be stripped before lint scan.
    assert violations == [], f"false positive in string literal: {violations}"


def test_oracle_keyword_in_comment_ignored():
    sql = """
    -- TODO: rewrite CONNECT BY into recursive CTE
    SELECT * FROM tbl;
    """
    assert lint_oracle_dialect(sql) == []


def test_assert_raises_on_oracle_sql():
    with pytest.raises(OracleOnlyDialectError, match="CONNECT BY"):
        assert_duckdb_portable("SELECT * FROM tbl CONNECT BY PRIOR id = parent_id")


def test_assert_passes_on_clean_sql():
    """Clean SQL must NOT raise."""
    assert_duckdb_portable("SELECT id FROM tbl WHERE active = 1")


def test_line_number_reported():
    """Violation messages must include the line number for actionability."""
    sql = "SELECT 1;\nSELECT NVL(x, 'fallback');\n"
    violations = lint_oracle_dialect(sql)
    assert any("line 2" in v for v in violations), f"missing line number: {violations}"


def test_multiple_violations_returned():
    """All violations reported, not just first."""
    sql = "SELECT NVL(a, '?'), DECODE(b, 1, 'x'), SYSDATE FROM dual"
    violations = lint_oracle_dialect(sql)
    assert len(violations) >= 4   # NVL + DECODE + SYSDATE + FROM DUAL
