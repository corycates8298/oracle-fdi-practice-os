-- seed_oracle.sql — Multi-client diverse-pattern seed for FDI Practice OS dev fixture.
--
-- Loaded automatically on first boot of gvenzl/oracle-free:23-slim by the
-- container-entrypoint-initdb.d hook. Runs as APP_USER=OAX_USER.
--
-- Demonstrates THE FOUR PATTERN FAMILIES the scanner+classifier must handle:
--   1. Oracle FDI baseline       (DW_*, FDI_*, HCDS_STG_*)
--   2. Tenant Alpha-style customer     (ROBUST_*, PRACTICE_*, WCV_DW_*, FAKE_*, EPBCS_*)
--   3. Tenant Bravo-style customer     (BRIDGED_*, COST_CENTER_DH no-prefix, DW_PBCS_X_EPBCS_* embedded marker)
--   4. ACME-style branded        (ACME_* — corpus learner has to DISCOVER this from frequency)
--   5. Z-shop style              (Z_* — rarer but real)
--
-- All grants funnel through the standard OAX$ role set so the scanner can
-- detect role-based access patterns. OAX$ roles are created at the top.

-- ─────────────────────────────────────────────────────────────────
-- 0. Switch into FREEPDB1 and OAX_USER schema
-- ─────────────────────────────────────────────────────────────────
--
-- gvenzl/oracle-free runs init scripts as SYS in CDB$ROOT. We must
-- explicitly switch container + schema to land objects in the right place.
-- (APP_USER=OAX_USER was already created in FREEPDB1 by the entrypoint.)
ALTER SESSION SET CONTAINER = FREEPDB1;
ALTER SESSION SET CURRENT_SCHEMA = OAX_USER;

-- ─────────────────────────────────────────────────────────────────
-- OAX$ roles (Alithya/FDI customer-managed analytics role set)
-- ─────────────────────────────────────────────────────────────────
-- Running as SYS in CDB → has full privileges. Roles are PDB-local once
-- we've switched container.
DECLARE
    PROCEDURE try_create_role(p_name VARCHAR2) IS
    BEGIN
        EXECUTE IMMEDIATE 'CREATE ROLE "' || p_name || '"';
    EXCEPTION
        WHEN OTHERS THEN
            NULL;       -- swallow: ORA-1921 (exists) or ORA-1031 (no priv)
    END;
BEGIN
    try_create_role('OAX$OAC');
    try_create_role('OAX$DC');
    try_create_role('OAX$DW');
    try_create_role('OAX$INFRA');
    try_create_role('OAX$SECURITY');
END;
/

-- ─────────────────────────────────────────────────────────────────
-- 1. Oracle FDI baseline (DW_*, FDI_*, HCDS_STG_*)
--    These represent what every FDI tenant ships with out-of-box.
--    The scanner MUST classify these as oracle-seeded.
-- ─────────────────────────────────────────────────────────────────

CREATE TABLE DW_GL_BALANCE_F (
    GL_BALANCE_ID       NUMBER(19,0)     NOT NULL PRIMARY KEY,
    PERIOD_NAME         VARCHAR2(30)     NOT NULL,
    ACCOUNT_CODE        VARCHAR2(64)     NOT NULL,
    LEDGER_ID           NUMBER(19,0)     NOT NULL,
    BALANCE_AMOUNT      NUMBER(20,4),
    -- Customer-extended columns (X_ prefix) — must be captured even though parent is seeded.
    X_PRACTICE_CODE     VARCHAR2(30),
    X_PRACTICE_DESC     VARCHAR2(255),
    LAST_UPDATE_DATE    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE DW_AP_INVOICE_F (
    INVOICE_ID          NUMBER(19,0)     NOT NULL PRIMARY KEY,
    SUPPLIER_ID         NUMBER(19,0)     NOT NULL,
    INVOICE_AMOUNT      NUMBER(20,4),
    INVOICE_DATE        DATE,
    X_PRACTICE_CODE     VARCHAR2(30),
    LAST_UPDATE_DATE    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE DW_AR_TRANSACTION_F (
    TRANSACTION_ID      NUMBER(19,0)     NOT NULL PRIMARY KEY,
    CUSTOMER_ID         NUMBER(19,0)     NOT NULL,
    TRANSACTION_AMOUNT  NUMBER(20,4),
    TRANSACTION_DATE    DATE,
    LAST_UPDATE_DATE    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE DW_WORKER_D (
    WORKER_ID           NUMBER(19,0)     NOT NULL PRIMARY KEY,
    WORKER_NAME         VARCHAR2(255),
    DEPARTMENT_ID       NUMBER(19,0),
    HIRE_DATE           DATE,
    X_PRACTICE_CODE     VARCHAR2(30),         -- customer extension
    LAST_UPDATE_DATE    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE DW_HEADCOUNT_SNAPSHOT_F (
    SNAPSHOT_ID         NUMBER(19,0)     NOT NULL PRIMARY KEY,
    SNAPSHOT_DATE       DATE             NOT NULL,
    DEPARTMENT_ID       NUMBER(19,0),
    HEADCOUNT           NUMBER(10,0),
    X_PRACTICE_CODE     VARCHAR2(30),         -- customer extension
    LAST_UPDATE_DATE    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE HCDS_STG_ADW_PCM_OUTBOUND_RVU_VALUE (
    STG_ID              NUMBER(19,0)     NOT NULL PRIMARY KEY,
    CPT_CODE            VARCHAR2(20),
    RVU_VALUE           NUMBER(10,4),
    EFFECTIVE_DATE      DATE,
    X_PRACTICE_CODE     VARCHAR2(30),         -- customer extension on healthcare staging
    LAST_UPDATE_DATE    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE FDI_SUBJECT_AREAS (
    SUBJECT_AREA_ID     NUMBER(19,0)     NOT NULL PRIMARY KEY,
    NAME                VARCHAR2(255)    NOT NULL,
    MODULE              VARCHAR2(100),
    DESCRIPTION         VARCHAR2(2000),
    IS_ACTIVE           NUMBER(1,0)      DEFAULT 1
);

CREATE TABLE FDI_AUDIT_LOG (
    AUDIT_ID            NUMBER(19,0)     NOT NULL PRIMARY KEY,
    EVENT_TIME          TIMESTAMP        DEFAULT CURRENT_TIMESTAMP,
    EVENT_TYPE          VARCHAR2(50),
    USER_NAME           VARCHAR2(255),
    DETAILS             CLOB
);

-- ─────────────────────────────────────────────────────────────────
-- 2. Tenant Alpha-style customer artifacts
--    Multi-tenant pattern: ROBUST_*, PRACTICE_*, WCV_DW_*, FAKE_*, EPBCS_*
-- ─────────────────────────────────────────────────────────────────

CREATE TABLE COST_CENTER_MASTER (
    -- No prefix — ambiguous to static classifier, classifier should flag
    -- as customer-custom based on domain coherence with surrounding tables.
    COST_CENTER_ID      NUMBER(19,0)     NOT NULL PRIMARY KEY,
    COST_CENTER_CODE    VARCHAR2(30)     NOT NULL,
    COST_CENTER_NAME    VARCHAR2(255),
    PARENT_CC_ID        NUMBER(19,0),
    IS_ACTIVE           NUMBER(1,0)      DEFAULT 1
);

CREATE TABLE HIERARCHY_RELATIONSHIPS (
    -- Closure table — no prefix. Classifier should see this with
    -- COST_CENTER_MASTER + ROBUST_FACT_COSTCENTER and group them.
    HIERARCHY_VERSION_NAME  VARCHAR2(100) NOT NULL,
    ANCESTOR_CC_ID          NUMBER(19,0)  NOT NULL,
    DESCENDANT_CC_ID        NUMBER(19,0)  NOT NULL,
    DEPTH                   NUMBER(5,0)   NOT NULL,
    CONSTRAINT PK_HIERARCHY_RELATIONSHIPS PRIMARY KEY (HIERARCHY_VERSION_NAME, ANCESTOR_CC_ID, DESCENDANT_CC_ID)
);

CREATE TABLE ROBUST_FACT_COSTCENTER (
    -- ROBUST_ is Cory's pattern for robust replacement of seeded facts.
    FACT_ID             NUMBER(19,0)     NOT NULL PRIMARY KEY,
    COST_CENTER_ID      NUMBER(19,0)     NOT NULL,
    PERIOD_NAME         VARCHAR2(30)     NOT NULL,
    ACTUAL_AMOUNT       NUMBER(20,4),
    BUDGET_AMOUNT       NUMBER(20,4),
    LAST_UPDATE_DATE    TIMESTAMP        DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE PRACTICE_EPIC_DICT (
    -- Hugh's pattern: compact practice-code dictionary.
    PRACTICE_CODE       VARCHAR2(30)     NOT NULL PRIMARY KEY,
    PRACTICE_NAME       VARCHAR2(255),
    PRACTICE_DESC       VARCHAR2(2000),
    L1_NAME             VARCHAR2(255),
    L2_NAME             VARCHAR2(255),
    L3_NAME             VARCHAR2(255)
);

CREATE TABLE WCV_DW_COST_CENTER_DH (
    -- Wide-Column-View extension wrapping seeded DW_COST_CENTER_DH.
    HIERARCHY_VERSION_NAME  VARCHAR2(100),
    BASE_LEVEL_CODE         VARCHAR2(30) NOT NULL,
    BASE_LEVEL_NAME         VARCHAR2(255),
    LEVEL1_CODE             VARCHAR2(30),
    LEVEL1_NAME             VARCHAR2(255),
    LEVEL2_CODE             VARCHAR2(30),
    LEVEL2_NAME             VARCHAR2(255),
    LEVEL3_CODE             VARCHAR2(30),
    LEVEL3_NAME             VARCHAR2(255)
);

CREATE TABLE FAKE_FACT_COSTCENTER (
    -- Test fixture — classifier should mark do_not_template:true on this.
    FAKE_FACT_ID        NUMBER(19,0)     NOT NULL PRIMARY KEY,
    COST_CENTER_CODE    VARCHAR2(30),
    AMOUNT              NUMBER(20,4)
);

-- Hugh's EPBCS view stack
CREATE TABLE EPBCS_PRCT_BASE (
    PARENTMEMBER        VARCHAR2(255),
    CHILDMEMBER         VARCHAR2(255),
    LEVELNBR            NUMBER(5,0),
    PRACTICE_TREE_FILTER VARCHAR2(50) DEFAULT 'PRACTICE'
);

-- ─────────────────────────────────────────────────────────────────
-- 3. Tenant Bravo 807-style: BRIDGED_*, embedded customer-marker mid-name
-- ─────────────────────────────────────────────────────────────────

CREATE TABLE BRIDGED_FACT_COSTCENTER (
    -- Customer-built bridged fact (different convention than ROBUST_).
    BRIDGED_FACT_ID     NUMBER(19,0)     NOT NULL PRIMARY KEY,
    FACT_COST_CENTER    VARCHAR2(30),
    PRACTICE_CODE       VARCHAR2(30),
    AMOUNT              NUMBER(20,4) DEFAULT 1
);

CREATE TABLE COST_CENTER_DH (
    -- No prefix at all (Tenant Bravo pattern) — classifier learns from context.
    HIERARCHY_VERSION_NAME  VARCHAR2(100),
    LEVEL0                  VARCHAR2(30),
    LEVEL1                  VARCHAR2(30),
    LEVEL2                  VARCHAR2(30),
    LEVEL3                  VARCHAR2(30)
);

CREATE TABLE DW_PBCS_X_EPBCS_PRACTICE_HIERARCHY (
    -- *** THE TRICKY CASE *** —
    -- DW_PBCS_ is an Oracle-seeded module prefix, but the embedded _X_EPBCS_
    -- mid-name marker tells you a customer extended it. Static classifier
    -- catches this via CUSTOMER_INFIX_MARKERS.
    HIERARCHY_ID        NUMBER(19,0)     NOT NULL PRIMARY KEY,
    PARENTMEMBER        VARCHAR2(255),
    CHILDMEMBER         VARCHAR2(255),
    LEVELNBR            NUMBER(5,0)
);

-- ─────────────────────────────────────────────────────────────────
-- 4. ACME-style branded prefix — corpus learner must DISCOVER this.
--    No entries for "ACME_" in our static catalog. The fact that 4+ tables
--    share this prefix is what tells the learner it's a customer convention.
-- ─────────────────────────────────────────────────────────────────

CREATE TABLE ACME_DIM_PRODUCT (
    PRODUCT_ID          NUMBER(19,0)     NOT NULL PRIMARY KEY,
    PRODUCT_SKU         VARCHAR2(50),
    PRODUCT_NAME        VARCHAR2(255),
    CATEGORY_ID         NUMBER(19,0)
);

CREATE TABLE ACME_DIM_CUSTOMER (
    CUSTOMER_ID         NUMBER(19,0)     NOT NULL PRIMARY KEY,
    CUSTOMER_NAME       VARCHAR2(255),
    SEGMENT             VARCHAR2(50)
);

CREATE TABLE ACME_FACT_REVENUE (
    REVENUE_ID          NUMBER(19,0)     NOT NULL PRIMARY KEY,
    PRODUCT_ID          NUMBER(19,0)     NOT NULL,
    CUSTOMER_ID         NUMBER(19,0)     NOT NULL,
    REVENUE_AMOUNT      NUMBER(20,4),
    REVENUE_DATE        DATE
);

CREATE TABLE ACME_BRIDGE_PRODUCT_CATEGORY (
    PRODUCT_ID          NUMBER(19,0)     NOT NULL,
    CATEGORY_ID         NUMBER(19,0)     NOT NULL,
    WEIGHT              NUMBER(6,4) DEFAULT 1.0,
    CONSTRAINT PK_ACME_BRIDGE PRIMARY KEY (PRODUCT_ID, CATEGORY_ID)
);

-- ─────────────────────────────────────────────────────────────────
-- 5. Z-shop style — minority pattern that some clients use.
-- ─────────────────────────────────────────────────────────────────

CREATE TABLE Z_CUSTOM_DIM_LOCATION (
    LOCATION_ID         NUMBER(19,0)     NOT NULL PRIMARY KEY,
    LOCATION_NAME       VARCHAR2(255),
    REGION              VARCHAR2(100),
    Z_INTERNAL_FLAG     NUMBER(1,0) DEFAULT 0
);

CREATE TABLE Z_AUDIT_TRAIL (
    AUDIT_ID            NUMBER(19,0)     NOT NULL PRIMARY KEY,
    EVENT_TIME          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    USER_NAME           VARCHAR2(255),
    EVENT_DETAILS       VARCHAR2(4000)
);

-- ─────────────────────────────────────────────────────────────────
-- 5a. Financial services client (bank / capital markets vertical)
--     Real FDI customers in FS use risk/regulatory naming. None of
--     these prefixes appear in the static catalog — corpus learner
--     and classifier must adjudicate by domain coherence.
-- ─────────────────────────────────────────────────────────────────

CREATE TABLE RISK_VAR_HISTORICAL_F (
    POSITION_DATE       DATE             NOT NULL,
    PORTFOLIO_ID        VARCHAR2(64)     NOT NULL,
    VAR_1D_99           NUMBER(20,4),
    VAR_10D_99          NUMBER(20,4),
    VAR_METHOD          VARCHAR2(30),
    CONSTRAINT PK_RISK_VAR PRIMARY KEY (POSITION_DATE, PORTFOLIO_ID)
);

CREATE TABLE POSITION_DAILY_F (
    POSITION_DATE       DATE             NOT NULL,
    INSTRUMENT_ID       VARCHAR2(64)     NOT NULL,
    NOTIONAL_AMOUNT     NUMBER(20,4),
    MARKET_VALUE        NUMBER(20,4),
    DESK_CODE           VARCHAR2(30)
);

CREATE TABLE BASEL_CAPITAL_TIER1_F (
    REPORTING_DATE      DATE             NOT NULL,
    LEGAL_ENTITY_ID     VARCHAR2(64)     NOT NULL,
    CET1_CAPITAL        NUMBER(20,4),
    TIER1_RATIO_PCT     NUMBER(6,3)
);

CREATE TABLE COUNTERPARTY_D (
    COUNTERPARTY_ID     VARCHAR2(64)     NOT NULL PRIMARY KEY,
    LEI_CODE            VARCHAR2(20),
    LEGAL_NAME          VARCHAR2(255),
    COUNTRY_CODE        VARCHAR2(3),
    RATING_SP           VARCHAR2(10)
);

-- ─────────────────────────────────────────────────────────────────
-- 5b. Insurance client (P&C carrier vertical)
-- ─────────────────────────────────────────────────────────────────

CREATE TABLE POLICY_INFORCE_F (
    POLICY_NUMBER       VARCHAR2(30)     NOT NULL PRIMARY KEY,
    EFFECTIVE_DATE      DATE,
    EXPIRY_DATE         DATE,
    ANNUAL_PREMIUM      NUMBER(20,4),
    PRODUCT_CODE        VARCHAR2(30),
    INSURED_LIVES       NUMBER(10,0)
);

CREATE TABLE CLAIM_RESERVE_F (
    CLAIM_ID            VARCHAR2(30)     NOT NULL PRIMARY KEY,
    POLICY_NUMBER       VARCHAR2(30),
    INCURRED_AMOUNT     NUMBER(20,4),
    PAID_AMOUNT         NUMBER(20,4),
    RESERVE_AMOUNT      NUMBER(20,4),
    LOSS_DATE           DATE
);

CREATE TABLE REINSURANCE_TREATY_D (
    TREATY_ID           VARCHAR2(30)     NOT NULL PRIMARY KEY,
    REINSURER_NAME      VARCHAR2(255),
    TREATY_TYPE         VARCHAR2(50),
    CESSION_PCT         NUMBER(6,3),
    EFFECTIVE_DATE      DATE
);

CREATE TABLE UNDERWRITING_DECISION_F (
    APPLICATION_ID      VARCHAR2(30)     NOT NULL PRIMARY KEY,
    DECISION_DATE       DATE,
    DECISION_CODE       VARCHAR2(20),
    UNDERWRITER_ID      VARCHAR2(30),
    RISK_SCORE          NUMBER(8,2)
);

-- ─────────────────────────────────────────────────────────────────
-- 5c. Retail / e-commerce client (banner-prefixed naming)
-- ─────────────────────────────────────────────────────────────────

CREATE TABLE SKU_MASTER_D (
    SKU_ID              VARCHAR2(50)     NOT NULL PRIMARY KEY,
    SKU_DESC            VARCHAR2(255),
    CATEGORY_CODE       VARCHAR2(30),
    BRAND_CODE          VARCHAR2(30),
    UNIT_COST           NUMBER(12,4)
);

CREATE TABLE STORE_OPERATIONS_F (
    STORE_ID            VARCHAR2(20)     NOT NULL,
    OP_DATE             DATE             NOT NULL,
    NET_SALES           NUMBER(20,4),
    TRAFFIC_COUNT       NUMBER(10,0),
    CONSTRAINT PK_STORE_OPS PRIMARY KEY (STORE_ID, OP_DATE)
);

CREATE TABLE MARKDOWN_OPTIMIZATION_F (
    SKU_ID              VARCHAR2(50)     NOT NULL,
    STORE_ID            VARCHAR2(20)     NOT NULL,
    MARKDOWN_DATE       DATE,
    ORIG_PRICE          NUMBER(12,2),
    MARKDOWN_PRICE      NUMBER(12,2)
);

CREATE TABLE LOYALTY_TRANSACTION_F (
    TRANSACTION_ID      VARCHAR2(50)     NOT NULL PRIMARY KEY,
    LOYALTY_MEMBER_ID   VARCHAR2(50),
    POINTS_EARNED       NUMBER(10,0),
    REDEMPTION_AMOUNT   NUMBER(12,2)
);

-- ─────────────────────────────────────────────────────────────────
-- 5d. Manufacturing client (BOM / routing / plant analytics)
-- ─────────────────────────────────────────────────────────────────

CREATE TABLE BOM_HEADER_D (
    BOM_ID              VARCHAR2(50)     NOT NULL PRIMARY KEY,
    PARENT_ITEM         VARCHAR2(50),
    BOM_TYPE            VARCHAR2(30),
    ALTERNATE_BOM       VARCHAR2(50),
    EFFECTIVE_DATE      DATE
);

CREATE TABLE ROUTING_OPERATION_D (
    ROUTING_ID          VARCHAR2(50)     NOT NULL,
    OPERATION_SEQ       NUMBER(5,0)      NOT NULL,
    WORK_CENTER         VARCHAR2(30),
    SETUP_TIME_MIN      NUMBER(8,2),
    RUN_TIME_PER_UNIT   NUMBER(8,4),
    CONSTRAINT PK_ROUTING PRIMARY KEY (ROUTING_ID, OPERATION_SEQ)
);

CREATE TABLE MACHINE_DOWNTIME_F (
    EVENT_ID            VARCHAR2(50)     NOT NULL PRIMARY KEY,
    MACHINE_ID          VARCHAR2(30),
    DOWN_START          TIMESTAMP,
    DOWN_END            TIMESTAMP,
    REASON_CODE         VARCHAR2(50)
);

CREATE TABLE PLANT_PRODUCTION_F (
    PLANT_CODE          VARCHAR2(20)     NOT NULL,
    PROD_DATE           DATE             NOT NULL,
    SKU_ID              VARCHAR2(50)     NOT NULL,
    QTY_PRODUCED        NUMBER(15,2)
);

-- ─────────────────────────────────────────────────────────────────
-- 5e. Higher-Ed / Public Sector client (grant-fund accounting)
-- ─────────────────────────────────────────────────────────────────

CREATE TABLE STUDENT_ENROLLMENT_F (
    ENROLLMENT_ID       VARCHAR2(30)     NOT NULL PRIMARY KEY,
    STUDENT_ID          VARCHAR2(30),
    TERM_CODE           VARCHAR2(10),
    COURSE_ID           VARCHAR2(30),
    CREDIT_HOURS        NUMBER(5,2)
);

CREATE TABLE COURSE_OFFERING_D (
    COURSE_ID           VARCHAR2(30)     NOT NULL PRIMARY KEY,
    COURSE_TITLE        VARCHAR2(255),
    DEPARTMENT_CODE     VARCHAR2(30),
    CREDIT_HOURS        NUMBER(5,2)
);

CREATE TABLE GRANT_FUND_F (
    GRANT_ID            VARCHAR2(30)     NOT NULL,
    FISCAL_PERIOD       VARCHAR2(10)     NOT NULL,
    AWARD_AMOUNT        NUMBER(20,2),
    EXPENDED_AMOUNT     NUMBER(20,2),
    GRANT_SPONSOR       VARCHAR2(255),
    CONSTRAINT PK_GRANT_FUND PRIMARY KEY (GRANT_ID, FISCAL_PERIOD)
);

CREATE TABLE FACULTY_APPOINTMENT_D (
    FACULTY_ID          VARCHAR2(30)     NOT NULL PRIMARY KEY,
    FACULTY_NAME        VARCHAR2(255),
    DEPARTMENT_CODE     VARCHAR2(30),
    APPT_TYPE           VARCHAR2(50)
);

-- ─────────────────────────────────────────────────────────────────
-- 5f. OBIA legacy carryover (Oracle BI Applications W_* tables)
--     Real customers migrating from OBIA → FDI often keep W_*_F /
--     W_*_D tables visible for a transition period. Static catalog
--     classifies these as oracle-seeded (legacy-OBIA).
-- ─────────────────────────────────────────────────────────────────

CREATE TABLE W_PARTY_D (
    -- OBIA legacy: party dimension from Oracle BI Apps
    PARTY_WID           NUMBER(19,0)     NOT NULL PRIMARY KEY,
    PARTY_NAME          VARCHAR2(255),
    PARTY_TYPE          VARCHAR2(30),
    CREATED_ON_DT       DATE
);

CREATE TABLE W_GL_BALANCE_F (
    -- OBIA legacy: GL balance fact (predates FDI's DW_GL_BALANCE_F)
    GL_BALANCE_WID      NUMBER(19,0)     NOT NULL PRIMARY KEY,
    LEDGER_WID          NUMBER(19,0),
    PERIOD_NAME         VARCHAR2(30),
    BALANCE_AMT         NUMBER(20,4)
);

-- ─────────────────────────────────────────────────────────────────
-- 5g. Lifecycle / versioned artifacts (must NOT be templated)
--     Real tenants accumulate these: archives from migrations,
--     versioned WIP tables, and SCD2 history.
-- ─────────────────────────────────────────────────────────────────

CREATE TABLE DW_GL_BALANCE_F_ARCH (
    -- Archive of the seeded DW_GL_BALANCE_F (snapshot before migration)
    GL_BALANCE_ID       NUMBER(19,0),
    PERIOD_NAME         VARCHAR2(30),
    ACCOUNT_CODE        VARCHAR2(64),
    BALANCE_AMOUNT      NUMBER(20,4)
);

CREATE TABLE COST_CENTER_MASTER_V2 (
    -- Versioned customer customization (active newer version)
    COST_CENTER_ID      NUMBER(19,0)     NOT NULL PRIMARY KEY,
    COST_CENTER_CODE    VARCHAR2(50),
    SEGMENT_1           VARCHAR2(50),
    SEGMENT_2           VARCHAR2(50),
    IS_ACTIVE           NUMBER(1,0)
);

CREATE TABLE POLICY_INFORCE_F_HIST (
    -- SCD type 2 history for insurance policies
    POLICY_NUMBER       VARCHAR2(30)     NOT NULL,
    VERSION_NUM         NUMBER(5,0)      NOT NULL,
    EFFECTIVE_FROM      DATE,
    EFFECTIVE_TO        DATE,
    ANNUAL_PREMIUM      NUMBER(20,4),
    CONSTRAINT PK_POLICY_HIST PRIMARY KEY (POLICY_NUMBER, VERSION_NUM)
);

-- ─────────────────────────────────────────────────────────────────
-- 6. Views (the OAC-facing layer)
--    Tenant Alpha + Tenant Bravo both expose dimensions to OAC via VIEWS, not tables.
-- ─────────────────────────────────────────────────────────────────

CREATE OR REPLACE VIEW EPBCS_PRCT AS
SELECT PARENTMEMBER, CHILDMEMBER, LEVELNBR, PRACTICE_TREE_FILTER
FROM EPBCS_PRCT_BASE
WHERE PRACTICE_TREE_FILTER = 'PRACTICE';

CREATE OR REPLACE VIEW EPBCS_PRCT_GSW AS
SELECT PARENTMEMBER, CHILDMEMBER, LEVELNBR, 'PRACTICE_GSW' AS PRACTICE_TREE_FILTER_GSW
FROM EPBCS_PRCT_BASE
WHERE PRACTICE_TREE_FILTER = 'PRACTICE';   -- in real Tenant Alpha this hits a different base; simplified for fixture

-- ─────────────────────────────────────────────────────────────────
-- 7. Sample data (small — just enough to make row counts non-zero
--    and for validation.sql to assert against).
-- ─────────────────────────────────────────────────────────────────

INSERT INTO FDI_SUBJECT_AREAS VALUES (1, 'Financials - General Ledger', 'FIN_GL', 'Oracle seeded GL subject area', 1);
INSERT INTO FDI_SUBJECT_AREAS VALUES (2, 'Financials - Payables', 'FIN_AP', 'Oracle seeded AP subject area', 1);
INSERT INTO FDI_SUBJECT_AREAS VALUES (3, 'Financials - Receivables', 'FIN_AR', 'Oracle seeded AR subject area', 1);
INSERT INTO FDI_SUBJECT_AREAS VALUES (4, 'HCM - Workforce', 'HCM_WF', 'Oracle seeded workforce subject area', 1);
INSERT INTO FDI_SUBJECT_AREAS VALUES (5, 'Healthcare - RVU Analytics', 'HCDS_RVU', 'Oracle seeded RVU staging', 1);
INSERT INTO FDI_SUBJECT_AREAS VALUES (6, 'Practice EPIC - Cost Center (CUSTOM)', 'CUST_PRACTICE', 'Tenant Alpha customization', 1);
INSERT INTO FDI_SUBJECT_AREAS VALUES (7, 'Practice EPIC - Practice Hierarchy (CUSTOM)', 'CUST_PRACTICE', 'Tenant Bravo customization', 1);
INSERT INTO FDI_SUBJECT_AREAS VALUES (8, 'ACME Healthcare - Revenue (CUSTOM)', 'CUST_ACME', 'ACME customization', 1);

INSERT INTO COST_CENTER_MASTER VALUES (100, '100', 'Cardiology', NULL, 1);
INSERT INTO COST_CENTER_MASTER VALUES (200, '200', 'Oncology', NULL, 1);
INSERT INTO COST_CENTER_MASTER VALUES (300, '300', 'Cardiology - Inpatient', 100, 1);

INSERT INTO HIERARCHY_RELATIONSHIPS VALUES ('Practice EPIC Current', 100, 100, 0);
INSERT INTO HIERARCHY_RELATIONSHIPS VALUES ('Practice EPIC Current', 100, 300, 1);
INSERT INTO HIERARCHY_RELATIONSHIPS VALUES ('Practice EPIC Current', 200, 200, 0);

INSERT INTO PRACTICE_EPIC_DICT VALUES ('100', 'Cardiology', 'Heart care', 'Medical', 'Specialty', 'Cardio');
INSERT INTO PRACTICE_EPIC_DICT VALUES ('200', 'Oncology', 'Cancer care', 'Medical', 'Specialty', 'Onco');

INSERT INTO ROBUST_FACT_COSTCENTER VALUES (1, 100, '2026-04', 1000000, 950000, CURRENT_TIMESTAMP);
INSERT INTO ROBUST_FACT_COSTCENTER VALUES (2, 200, '2026-04', 800000, 850000, CURRENT_TIMESTAMP);

INSERT INTO ACME_DIM_PRODUCT VALUES (1, 'SKU-001', 'Widget A', 1);
INSERT INTO ACME_DIM_PRODUCT VALUES (2, 'SKU-002', 'Widget B', 1);
INSERT INTO ACME_DIM_CUSTOMER VALUES (1, 'Acme Corp', 'Enterprise');
INSERT INTO ACME_FACT_REVENUE VALUES (1, 1, 1, 5000.00, DATE '2026-04-01');

INSERT INTO Z_CUSTOM_DIM_LOCATION VALUES (1, 'Las Vegas HQ', 'West', 0);
INSERT INTO Z_AUDIT_TRAIL VALUES (1, CURRENT_TIMESTAMP, 'OAX_USER', 'Initial seed loaded');

INSERT INTO BRIDGED_FACT_COSTCENTER VALUES (1, '100', '100', 1);
INSERT INTO BRIDGED_FACT_COSTCENTER VALUES (2, '200', '200', 1);

INSERT INTO DW_PBCS_X_EPBCS_PRACTICE_HIERARCHY VALUES (1, 'Practice', 'PR_100', 0);
INSERT INTO DW_PBCS_X_EPBCS_PRACTICE_HIERARCHY VALUES (2, 'Practice', 'PR_200', 0);

-- Financial services sample
INSERT INTO COUNTERPARTY_D VALUES ('CP-001', '5493001KJTIIGC8Y1R12', 'Global Bank Corp', 'US', 'AA');
INSERT INTO POSITION_DAILY_F VALUES (DATE '2026-04-01', 'GOVT-10Y-US', 100000000, 99500000, 'RATES-NY');
INSERT INTO RISK_VAR_HISTORICAL_F VALUES (DATE '2026-04-01', 'PORTFOLIO-MAIN', 1250000, 3800000, 'HISTORICAL_SIM');
INSERT INTO BASEL_CAPITAL_TIER1_F VALUES (DATE '2026-04-01', 'LE-US-001', 8500000000, 13.250);

-- Insurance sample
INSERT INTO POLICY_INFORCE_F VALUES ('POL-100001', DATE '2026-01-01', DATE '2027-01-01', 1200.00, 'HOME-STD', 2);
INSERT INTO CLAIM_RESERVE_F VALUES ('CLM-2026-001', 'POL-100001', 45000, 12000, 33000, DATE '2026-03-15');
INSERT INTO REINSURANCE_TREATY_D VALUES ('TRTY-001', 'Munich Re', 'Quota Share', 30.000, DATE '2026-01-01');

-- Retail sample
INSERT INTO SKU_MASTER_D VALUES ('SKU-RT-9001', 'Premium Coffee Mug', 'HOME-001', 'HOUSE', 2.50);
INSERT INTO STORE_OPERATIONS_F VALUES ('ST-NYC-01', DATE '2026-04-15', 18500.50, 412);
INSERT INTO MARKDOWN_OPTIMIZATION_F VALUES ('SKU-RT-9001', 'ST-NYC-01', DATE '2026-04-10', 12.99, 9.99);

-- Manufacturing sample
INSERT INTO BOM_HEADER_D VALUES ('BOM-A-001', 'ASSY-A', 'PRIMARY', NULL, DATE '2026-01-01');
INSERT INTO MACHINE_DOWNTIME_F VALUES ('EVT-001', 'CNC-04', TIMESTAMP '2026-04-15 08:30:00', TIMESTAMP '2026-04-15 11:15:00', 'TOOL-WEAR');
INSERT INTO PLANT_PRODUCTION_F VALUES ('PLT-OH-01', DATE '2026-04-15', 'SKU-RT-9001', 2400);

-- Higher-Ed sample
INSERT INTO COURSE_OFFERING_D VALUES ('CS-101', 'Intro to Computer Science', 'CS', 4);
INSERT INTO STUDENT_ENROLLMENT_F VALUES ('ENR-2026-S-001', 'STU-100001', '2026-SPR', 'CS-101', 4);
INSERT INTO GRANT_FUND_F VALUES ('NSF-2026-9001', '2026-Q2', 750000, 285000, 'National Science Foundation');

-- OBIA-legacy sample
INSERT INTO W_PARTY_D VALUES (1001, 'Acme Corp', 'CUSTOMER', DATE '2024-01-01');
INSERT INTO W_GL_BALANCE_F VALUES (50001, 1, '2026-04', 1500000.00);

-- Lifecycle artifacts sample (should NOT be templated)
INSERT INTO DW_GL_BALANCE_F_ARCH VALUES (1, '2025-01', 'ACCT-001', 999999.99);
INSERT INTO COST_CENTER_MASTER_V2 VALUES (100, '100-V2', 'CORP', 'CARDIO', 1);
INSERT INTO POLICY_INFORCE_F_HIST VALUES ('POL-100001', 1, DATE '2026-01-01', DATE '2026-06-30', 1100.00);

COMMIT;

-- ─────────────────────────────────────────────────────────────────
-- 8. Grants — all customer-custom + customer-extended seeded objects
--    fan out to the OAX$ role set. Scanner should detect this pattern.
-- ─────────────────────────────────────────────────────────────────

BEGIN
    FOR rec IN (
        SELECT table_name FROM user_tables
        -- Exclude all seeded-pattern tables — they get a separate baseline grant
        WHERE table_name NOT LIKE 'DW\_%' ESCAPE '\'
          AND table_name NOT LIKE 'HCDS\_%' ESCAPE '\'
          AND table_name NOT LIKE 'FDI\_%' ESCAPE '\'
          AND table_name NOT LIKE 'W\_%' ESCAPE '\'       -- OBIA legacy
          AND table_name NOT LIKE 'WC\_%' ESCAPE '\'
          AND table_name NOT LIKE 'WI\_%' ESCAPE '\'
          AND table_name NOT LIKE 'WLS\_%' ESCAPE '\'
          -- Lifecycle artifacts (archive / backup / temp / _HIST / _V<n>) MUST NOT
          -- receive standard grants — they're either dead or not ready.
          AND table_name NOT LIKE '%\_ARCH' ESCAPE '\'
          AND table_name NOT LIKE '%\_BKUP' ESCAPE '\'
          AND table_name NOT LIKE '%\_HIST' ESCAPE '\'
          AND table_name NOT LIKE '%\_V_' ESCAPE '\'
          AND table_name NOT LIKE '%\_V__' ESCAPE '\'
        UNION ALL
        SELECT view_name FROM user_views
    ) LOOP
        FOR role_name IN (SELECT 'OAX$OAC' AS r FROM dual UNION ALL
                          SELECT 'OAX$DC' FROM dual UNION ALL
                          SELECT 'OAX$DW' FROM dual UNION ALL
                          SELECT 'OAX$INFRA' FROM dual UNION ALL
                          SELECT 'OAX$SECURITY' FROM dual) LOOP
            BEGIN
                EXECUTE IMMEDIATE 'GRANT SELECT ON ' || rec.table_name || ' TO "' || role_name.r || '"';
            EXCEPTION
                WHEN OTHERS THEN NULL;
            END;
        END LOOP;
    END LOOP;
END;
/

-- DW_* tables get SELECT to OAC role only (mirrors real FDI baseline)
BEGIN
    FOR rec IN (
        SELECT table_name FROM user_tables
        WHERE table_name LIKE 'DW\_%' ESCAPE '\'
           OR table_name LIKE 'HCDS\_%' ESCAPE '\'
    ) LOOP
        BEGIN
            EXECUTE IMMEDIATE 'GRANT SELECT ON ' || rec.table_name || ' TO "OAX$OAC"';
        EXCEPTION WHEN OTHERS THEN NULL;
        END;
    END LOOP;
END;
/

COMMIT;

PROMPT
PROMPT === FDI Practice OS dev fixture seeded ===
PROMPT Tables created:
SELECT COUNT(*) || ' tables' FROM user_tables;
SELECT COUNT(*) || ' views' FROM user_views;
PROMPT
PROMPT Scan with:
PROMPT   practice scan --connector oracle \
PROMPT     --connect 'OAX_USER/AdminPass123@//<host>:1521/FREEPDB1' \
PROMPT     --schema OAX_USER \
PROMPT     --out /tmp/fixture-scan.json
PROMPT
