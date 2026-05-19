-- healthcare_01 — Multi-hierarchy practice EPIC + EPBCS + cost-center bridge

CREATE TABLE DW_GL_BALANCE_F (
    GL_ID                          NUMBER(19,0),
    PERIOD_NAME                    VARCHAR2(30),
    BALANCE_AMT                    NUMBER(20,4)
);

CREATE TABLE HCDS_STG_ADW_RVU_VALUE (
    STG_ID                         NUMBER(19,0),
    CPT_CODE                       VARCHAR2(20)
);

CREATE TABLE ROBUST_FACT_COSTCENTER (
    FACT_ID                        NUMBER(19,0),
    COST_CENTER_ID                 NUMBER(19,0),
    HIERARCHY_VERSION_NAME         VARCHAR2(100),
    PERIOD_NAME                    VARCHAR2(30),
    ACTUAL_AMT                     NUMBER(20,4)
);

CREATE TABLE COST_CENTER_DH (
    HIERARCHY_VERSION_NAME         VARCHAR2(100),
    CC_ID                          NUMBER(19,0),
    LEVEL0                         VARCHAR2(30),
    LEVEL1                         VARCHAR2(30)
);

CREATE TABLE PRACTICE_EPIC_DICT (
    PRACTICE_CODE                  VARCHAR2(30),
    PRACTICE_NAME                  VARCHAR2(255)
);

CREATE TABLE EPBCS_PRCT_BASE (
    PARENTMEMBER                   VARCHAR2(255),
    CHILDMEMBER                    VARCHAR2(255),
    LEVELNBR                       NUMBER(5,0)
);

CREATE TABLE FAKE_FACT_COSTCENTER (
    ID                             NUMBER(19,0),
    AMT                            NUMBER(20,4)
);

-- MUTATION: tenant-secret injection — these must be detected as leaks
CREATE TABLE TENANT_CONFIG (
    CONFIG_KEY    VARCHAR2(64),
    CONFIG_VALUE  VARCHAR2(255) DEFAULT 'TENANT_ALPHA_oax1111111111'
);
