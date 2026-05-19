-- 001_cost_center_master.sql
-- Practice EPIC Cost Center master dim (template — {{ }} placeholders substituted at deploy time)

CREATE TABLE {{ schema_owner }}.COST_CENTER_MASTER (
    CC_ID                VARCHAR2(50)  NOT NULL,
    HIERARCHY_TYPE       VARCHAR2(50)  NOT NULL,
    HIERARCHY_VERSION_NAME VARCHAR2(100),
    PARENT_CC_ID         VARCHAR2(50),
    LEVEL_DEPTH          NUMBER,
    IS_LEAF              CHAR(1) DEFAULT 'N',
    CATEGORY_ASSIGNMENT  VARCHAR2(100),
    BALANCE_SIGN         CHAR(1),
    NAME                 VARCHAR2(200),
    CREATED_AT           TIMESTAMP DEFAULT SYSTIMESTAMP,
    UPDATED_AT           TIMESTAMP DEFAULT SYSTIMESTAMP,
    CONSTRAINT PK_COST_CENTER_MASTER PRIMARY KEY (CC_ID, HIERARCHY_TYPE)
);

CREATE INDEX IX_CCMASTER_PARENT ON {{ schema_owner }}.COST_CENTER_MASTER (PARENT_CC_ID);
CREATE INDEX IX_CCMASTER_HIERV  ON {{ schema_owner }}.COST_CENTER_MASTER (HIERARCHY_VERSION_NAME);

-- Populate from the three pre-built FDI hierarchy views (Current, GSW, Base)
INSERT INTO {{ schema_owner }}.COST_CENTER_MASTER
    (CC_ID, HIERARCHY_TYPE, HIERARCHY_VERSION_NAME, PARENT_CC_ID, NAME)
SELECT
    BASE_LEVEL_CODE                AS CC_ID,
    'Practice EPIC Current'        AS HIERARCHY_TYPE,
    '{{ hierarchy_version_filter_current }}' AS HIERARCHY_VERSION_NAME,
    LEVEL28_CODE                   AS PARENT_CC_ID,
    BASE_LEVEL_NAME                AS NAME
FROM {{ source_dh_view }}
WHERE HIERARCHY_VERSION_NAME = '{{ hierarchy_version_filter_current }}';

INSERT INTO {{ schema_owner }}.COST_CENTER_MASTER
    (CC_ID, HIERARCHY_TYPE, HIERARCHY_VERSION_NAME, PARENT_CC_ID, NAME)
SELECT
    BASE_LEVEL_CODE                AS CC_ID,
    'Practice EPIC GSW'            AS HIERARCHY_TYPE,
    '{{ hierarchy_version_filter_gsw }}' AS HIERARCHY_VERSION_NAME,
    LEVEL28_CODE                   AS PARENT_CC_ID,
    BASE_LEVEL_NAME                AS NAME
FROM {{ source_dh_gsw_view }};

-- IS_LEAF in a 2nd pass via NOT EXISTS on children
MERGE INTO {{ schema_owner }}.COST_CENTER_MASTER tgt
USING (
    SELECT m.CC_ID, m.HIERARCHY_TYPE,
           CASE WHEN NOT EXISTS (
               SELECT 1 FROM {{ schema_owner }}.COST_CENTER_MASTER c
               WHERE c.PARENT_CC_ID = m.CC_ID AND c.HIERARCHY_TYPE = m.HIERARCHY_TYPE
           ) THEN 'Y' ELSE 'N' END AS IS_LEAF_NEW
    FROM {{ schema_owner }}.COST_CENTER_MASTER m
) src
ON (tgt.CC_ID = src.CC_ID AND tgt.HIERARCHY_TYPE = src.HIERARCHY_TYPE)
WHEN MATCHED THEN UPDATE SET tgt.IS_LEAF = src.IS_LEAF_NEW;

-- LEVEL_DEPTH via recursive CTE walk
MERGE INTO {{ schema_owner }}.COST_CENTER_MASTER tgt
USING (
    WITH depths (CC_ID, HIERARCHY_TYPE, LEVEL_DEPTH) AS (
        SELECT CC_ID, HIERARCHY_TYPE, 0
        FROM {{ schema_owner }}.COST_CENTER_MASTER
        WHERE PARENT_CC_ID IS NULL
        UNION ALL
        SELECT m.CC_ID, m.HIERARCHY_TYPE, d.LEVEL_DEPTH + 1
        FROM {{ schema_owner }}.COST_CENTER_MASTER m
        JOIN depths d ON m.PARENT_CC_ID = d.CC_ID
                     AND m.HIERARCHY_TYPE = d.HIERARCHY_TYPE
    )
    SELECT CC_ID, HIERARCHY_TYPE, MAX(LEVEL_DEPTH) AS LEVEL_DEPTH
    FROM depths GROUP BY CC_ID, HIERARCHY_TYPE
) src
ON (tgt.CC_ID = src.CC_ID AND tgt.HIERARCHY_TYPE = src.HIERARCHY_TYPE)
WHEN MATCHED THEN UPDATE SET tgt.LEVEL_DEPTH = src.LEVEL_DEPTH;

COMMIT;
