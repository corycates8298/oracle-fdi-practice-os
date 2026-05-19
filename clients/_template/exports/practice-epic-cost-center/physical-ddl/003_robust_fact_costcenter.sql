-- 003_robust_fact_costcenter.sql
-- Robust fact table consuming validated hierarchies above.

CREATE TABLE {{ schema_owner }}.ROBUST_FACT_COSTCENTER (
    CC_ID             VARCHAR2(50)  NOT NULL,
    HIERARCHY_TYPE    VARCHAR2(50)  NOT NULL,
    PERIOD_NAME       VARCHAR2(20)  NOT NULL,
    VALUE             NUMBER(18,2),
    LOAD_TS           TIMESTAMP DEFAULT SYSTIMESTAMP,
    CONSTRAINT PK_ROBUST_FACT_COSTCENTER
        PRIMARY KEY (CC_ID, HIERARCHY_TYPE, PERIOD_NAME),
    CONSTRAINT FK_ROBUST_FACT_CCMASTER
        FOREIGN KEY (CC_ID, HIERARCHY_TYPE)
        REFERENCES {{ schema_owner }}.COST_CENTER_MASTER (CC_ID, HIERARCHY_TYPE)
);

CREATE INDEX IX_ROBUST_FACT_PERIOD ON {{ schema_owner }}.ROBUST_FACT_COSTCENTER (PERIOD_NAME);
CREATE INDEX IX_ROBUST_FACT_HIER   ON {{ schema_owner }}.ROBUST_FACT_COSTCENTER (HIERARCHY_TYPE);

-- Initial population: 0 rows expected (real fact data loads in subsequent pipeline)
-- Verified Tenant Alpha 2026-05-10: no synthetic FAKE_FACT CC IDs match the master, so 0 rows is correct.
