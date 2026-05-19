-- hostile_names_01 — Names that contradict structure — classifier honesty test

CREATE TABLE FACT_POLICY_DIM (
    POLICY_ID                      VARCHAR2(30),
    POLICY_NAME                    VARCHAR2(255),
    ACTIVE                         NUMBER(1,0)
);

CREATE TABLE DIM_REVENUE_FACT (
    TXN_ID                         VARCHAR2(50),
    TXN_DATE                       DATE,
    AMOUNT                         NUMBER(20,4),
    QTY                            NUMBER(15,2)
);

CREATE TABLE ARCHIVE_CURRENT (
    OBJ_ID                         VARCHAR2(30),
    DATA                           VARCHAR2(4000),
    ACTIVE_FLAG                    NUMBER(1,0)
);

CREATE TABLE W_CUSTOM_FACT (
    CUSTOM_ID                      VARCHAR2(30),
    METRIC                         NUMBER(20,4)
);

CREATE TABLE Z_ORACLE_SEEDED_LOOKUP (
    CODE                           VARCHAR2(30),
    "DESC"                         VARCHAR2(255)
);

CREATE TABLE ACCOUNT (
    ACCOUNT_ID                     NUMBER(19,0),
    NAME                           VARCHAR2(255)
);

CREATE TABLE DROP_TABLE_USERS (
    USER_ID                        NUMBER(19,0),
    NAME                           VARCHAR2(255)
);
