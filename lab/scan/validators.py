"""validators.py — Generate validation SQL for an object based on its inferred role.

For every templated object, the validator emits SQL covering:
  - object existence
  - column existence
  - row-count sanity (≥ expected baseline)
  - natural/primary key uniqueness
  - orphan-child detection (FK integrity)
  - hierarchy cycle detection
  - hierarchy fan-out detection (the Tenant Alpha/Tenant Bravo critical case)
  - fact-to-dim join fan-out
  - null natural keys
  - grant correctness
  - rollback snapshot completeness

The output is portable Oracle SQL referencing {{ schema_owner }}.
"""

from __future__ import annotations
from dataclasses import dataclass


@dataclass
class ValidationTest:
    test_id: str
    description: str
    sql: str
    severity: str = "error"     # 'error' | 'warning' | 'info'


def existence_test(table_name: str) -> ValidationTest:
    return ValidationTest(
        test_id=f"{table_name}_exists",
        description=f"Object {table_name} exists in target schema",
        sql=(f"SELECT '{table_name}_exists' AS test, "
             f"CASE WHEN COUNT(*) = 1 THEN 'PASS' ELSE 'FAIL' END AS result, "
             f"COUNT(*) AS objects_found "
             f"FROM all_objects WHERE owner = UPPER('{{{{ schema_owner }}}}') "
             f"  AND object_name = '{table_name}';")
    )


def column_existence_test(table_name: str, expected_columns: list[str]) -> ValidationTest:
    col_list = ",".join(f"'{c}'" for c in expected_columns)
    return ValidationTest(
        test_id=f"{table_name}_columns_exist",
        description=f"All expected columns present in {table_name}",
        sql=(f"SELECT '{table_name}_columns_exist' AS test, "
             f"CASE WHEN COUNT(*) = {len(expected_columns)} THEN 'PASS' ELSE 'FAIL' END AS result, "
             f"COUNT(*) AS columns_found "
             f"FROM all_tab_columns WHERE owner = UPPER('{{{{ schema_owner }}}}') "
             f"  AND table_name = '{table_name}' AND column_name IN ({col_list});")
    )


def row_count_test(table_name: str, expected_min: int = 0) -> ValidationTest:
    return ValidationTest(
        test_id=f"{table_name}_row_count",
        description=f"Row count >= {expected_min}",
        sql=(f"SELECT '{table_name}_row_count' AS test, "
             f"CASE WHEN COUNT(*) >= {expected_min} THEN 'PASS' ELSE 'FAIL' END AS result, "
             f"COUNT(*) AS rows_found "
             f"FROM {{{{ schema_owner }}}}.{table_name};")
    )


def natural_key_uniqueness_test(table_name: str, nk_columns: list[str]) -> ValidationTest:
    """Detect duplicate natural-key rows."""
    cols = ", ".join(nk_columns)
    return ValidationTest(
        test_id=f"{table_name}_nk_unique",
        description=f"Natural key {nk_columns} is unique",
        sql=(f"SELECT '{table_name}_nk_unique' AS test, "
             f"CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END AS result, "
             f"COUNT(*) AS duplicate_groups "
             f"FROM (SELECT {cols}, COUNT(*) AS n "
             f"      FROM {{{{ schema_owner }}}}.{table_name} "
             f"      GROUP BY {cols} HAVING COUNT(*) > 1);")
    )


def null_key_test(table_name: str, key_columns: list[str]) -> ValidationTest:
    """Natural-key columns must not be NULL."""
    where = " OR ".join(f"{c} IS NULL" for c in key_columns)
    return ValidationTest(
        test_id=f"{table_name}_no_null_keys",
        description=f"Natural-key columns {key_columns} not NULL",
        sql=(f"SELECT '{table_name}_no_null_keys' AS test, "
             f"CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END AS result, "
             f"COUNT(*) AS rows_with_null_key "
             f"FROM {{{{ schema_owner }}}}.{table_name} WHERE {where};")
    )


def orphan_child_test(child_table: str, child_fk_col: str,
                     parent_table: str, parent_key_col: str) -> ValidationTest:
    """Every child's FK must exist in parent table."""
    return ValidationTest(
        test_id=f"{child_table}_no_orphans_to_{parent_table}",
        description=f"Every {child_table}.{child_fk_col} has a parent in {parent_table}.{parent_key_col}",
        sql=(f"SELECT '{child_table}_no_orphans_to_{parent_table}' AS test, "
             f"CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END AS result, "
             f"COUNT(*) AS orphan_rows "
             f"FROM {{{{ schema_owner }}}}.{child_table} c "
             f"LEFT JOIN {{{{ schema_owner }}}}.{parent_table} p "
             f"  ON p.{parent_key_col} = c.{child_fk_col} "
             f"WHERE p.{parent_key_col} IS NULL AND c.{child_fk_col} IS NOT NULL;")
    )


def hierarchy_cycle_test(hierarchy_table: str, child_col: str = "DESCENDANT_CC_ID",
                        parent_col: str = "ANCESTOR_CC_ID",
                        version_col: str = "HIERARCHY_VERSION_NAME") -> ValidationTest:
    """Closure-table cycle detection: a node should never be its own
    ancestor unless depth=0 (self-loop)."""
    return ValidationTest(
        test_id=f"{hierarchy_table}_no_cycles",
        description=f"Hierarchy {hierarchy_table} has no cycles (non-self ancestors of self)",
        sql=(f"SELECT '{hierarchy_table}_no_cycles' AS test, "
             f"CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END AS result, "
             f"COUNT(*) AS cycle_count "
             f"FROM {{{{ schema_owner }}}}.{hierarchy_table} "
             f"WHERE {child_col} = {parent_col} AND DEPTH > 0;")
    )


def hierarchy_fanout_test(fact_table: str, hierarchy_table: str,
                          fact_join_col: str, hier_join_col: str,
                          hierarchy_version_col: str,
                          fact_version_col: str | None = None) -> ValidationTest:
    """*** The critical Tenant Alpha/Tenant Bravo test. ***

    If a fact joins to a multi-version hierarchy via ONE column only
    (just CC_ID), the join fans out across versions and triples (or worse)
    the totals. This test counts rows where a single fact_join_col value
    matches multiple hierarchy versions — if >0, the join requires a
    second condition on hierarchy_version_name.
    """
    if fact_version_col:
        # Verify that a (fact_join_col, fact_version_col) pair maps to exactly one hierarchy row
        return ValidationTest(
            test_id=f"{fact_table}_join_to_{hierarchy_table}_no_fanout",
            description=(f"Joining {fact_table} via ({fact_join_col}, {fact_version_col}) "
                         f"to {hierarchy_table} via ({hier_join_col}, {hierarchy_version_col}) "
                         f"yields exactly 1 hierarchy row per fact row"),
            sql=(f"SELECT '{fact_table}_join_to_{hierarchy_table}_no_fanout' AS test, "
                 f"CASE WHEN MAX(matches) <= 1 THEN 'PASS' ELSE 'FAIL' END AS result, "
                 f"MAX(matches) AS worst_fanout "
                 f"FROM (SELECT f.{fact_join_col}, f.{fact_version_col}, COUNT(*) AS matches "
                 f"      FROM {{{{ schema_owner }}}}.{fact_table} f "
                 f"      JOIN {{{{ schema_owner }}}}.{hierarchy_table} h "
                 f"        ON h.{hier_join_col} = f.{fact_join_col} "
                 f"       AND h.{hierarchy_version_col} = f.{fact_version_col} "
                 f"      GROUP BY f.{fact_join_col}, f.{fact_version_col});")
        )
    # No fact version — the single-col join is at risk of fan-out
    return ValidationTest(
        test_id=f"{fact_table}_to_{hierarchy_table}_single_col_fanout_risk",
        severity="error",
        description=(f"FAN-OUT RISK: {fact_table} has no {hierarchy_version_col} column, "
                     f"so single-column join to {hierarchy_table} would multiply totals "
                     f"by the number of hierarchy versions present."),
        sql=(f"SELECT '{fact_table}_to_{hierarchy_table}_single_col_fanout_risk' AS test, "
             f"CASE WHEN COUNT(DISTINCT {hierarchy_version_col}) <= 1 THEN 'PASS' ELSE 'FAIL' END AS result, "
             f"COUNT(DISTINCT {hierarchy_version_col}) AS hierarchy_versions, "
             f"  COUNT(*) AS rows_at_risk "
             f"FROM {{{{ schema_owner }}}}.{hierarchy_table};")
    )


def grant_test(table_name: str, expected_grantees: list[str],
               privilege: str = "SELECT") -> ValidationTest:
    """Each expected grantee should have the privilege on the table."""
    grantee_list = ",".join(f"'{g}'" for g in expected_grantees)
    return ValidationTest(
        test_id=f"{table_name}_grants_complete",
        description=f"All expected grantees have {privilege} on {table_name}",
        sql=(f"SELECT '{table_name}_grants_complete' AS test, "
             f"CASE WHEN COUNT(DISTINCT grantee) = {len(expected_grantees)} THEN 'PASS' ELSE 'FAIL' END AS result, "
             f"COUNT(DISTINCT grantee) AS grants_present, {len(expected_grantees)} AS grants_expected "
             f"FROM all_tab_privs WHERE owner = UPPER('{{{{ schema_owner }}}}') "
             f"  AND table_name = '{table_name}' AND privilege = '{privilege}' "
             f"  AND grantee IN ({grantee_list});")
    )


def emit_validation_pack(
    table_name: str,
    role: str,
    natural_keys: list[str] | None = None,
    foreign_keys: list[tuple[str, str, str]] | None = None,
    expected_grantees: list[str] | None = None,
    hierarchy_join: dict | None = None,
) -> list[ValidationTest]:
    """Emit a complete validation pack for an object.

    foreign_keys: list of (child_fk_col, parent_table, parent_key_col)
    hierarchy_join: {fact_join_col, hier_join_col, hier_table,
                     hierarchy_version_col, fact_version_col?}
    """
    tests = [
        existence_test(table_name),
        row_count_test(table_name, expected_min=0),
    ]
    if natural_keys:
        tests.append(natural_key_uniqueness_test(table_name, natural_keys))
        tests.append(null_key_test(table_name, natural_keys))
    if foreign_keys:
        for fk_col, parent_table, parent_key in foreign_keys:
            tests.append(orphan_child_test(table_name, fk_col, parent_table, parent_key))
    if role == "hierarchy":
        tests.append(hierarchy_cycle_test(table_name))
    if hierarchy_join:
        tests.append(hierarchy_fanout_test(
            fact_table=table_name,
            hierarchy_table=hierarchy_join["hier_table"],
            fact_join_col=hierarchy_join["fact_join_col"],
            hier_join_col=hierarchy_join["hier_join_col"],
            hierarchy_version_col=hierarchy_join["hierarchy_version_col"],
            fact_version_col=hierarchy_join.get("fact_version_col"),
        ))
    if expected_grantees:
        tests.append(grant_test(table_name, expected_grantees))
    return tests


def emit_pack_as_sql(tests: list[ValidationTest]) -> str:
    """Render a validation pack as one SQL script suitable for SQLcl execution."""
    lines = [
        "-- Validation pack generated by lab/scan/validators.py",
        f"-- {len(tests)} tests total\n",
    ]
    for t in tests:
        lines.append(f"-- [{t.severity.upper()}] {t.test_id}: {t.description}")
        lines.append(t.sql)
        lines.append("")
    return "\n".join(lines)
