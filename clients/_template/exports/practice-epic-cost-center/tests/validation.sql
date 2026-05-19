-- validation.sql — Post-deploy validation suite for practice-epic-cost-center
-- Each query returns a single row with PASS/FAIL semantics.

-- Test 1: master row counts by hierarchy type
SELECT 'master_row_counts' AS test,
       CASE
         WHEN current_count = 288 AND gsw_count = 145 AND base_count >= 38
         THEN 'PASS' ELSE 'FAIL'
       END AS result,
       current_count, gsw_count, base_count
FROM (
  SELECT
    SUM(CASE WHEN HIERARCHY_TYPE = 'Practice EPIC Current' THEN 1 ELSE 0 END) AS current_count,
    SUM(CASE WHEN HIERARCHY_TYPE = 'Practice EPIC GSW'     THEN 1 ELSE 0 END) AS gsw_count,
    SUM(CASE WHEN HIERARCHY_TYPE = 'Practice EPIC Base'    THEN 1 ELSE 0 END) AS base_count
  FROM {{ schema_owner }}.COST_CENTER_MASTER
);

-- Test 2: closure arithmetic — total relationships ≥ expected from GSW + Current trees
SELECT 'closure_arithmetic' AS test,
       CASE WHEN COUNT(*) >= 1238 THEN 'PASS' ELSE 'FAIL' END AS result,
       COUNT(*) AS rows_found
FROM {{ schema_owner }}.HIERARCHY_RELATIONSHIPS;

-- Test 3: grants present on all 3 tables to all 5 roles (15 grants)
SELECT 'grants' AS test,
       CASE WHEN COUNT(*) >= 15 THEN 'PASS' ELSE 'FAIL' END AS result,
       COUNT(*) AS grants_found
FROM ALL_TAB_PRIVS
WHERE TABLE_SCHEMA = '{{ schema_owner }}'
  AND TABLE_NAME IN ('COST_CENTER_MASTER', 'HIERARCHY_RELATIONSHIPS', 'ROBUST_FACT_COSTCENTER')
  AND PRIVILEGE = 'SELECT';
