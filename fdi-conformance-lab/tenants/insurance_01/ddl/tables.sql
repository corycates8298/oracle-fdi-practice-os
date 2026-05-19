-- insurance_01 — P&C carrier — policy / claim / SCD2 customer / archive

CREATE TABLE DW_AP_INVOICE_F (
    INVOICE_ID                     NUMBER(19,0),
    AMT                            NUMBER(20,4)
);

CREATE TABLE POLICY_INFORCE_F (
    POLICY_NUMBER                  VARCHAR2(30),
    EFFECTIVE_DATE                 DATE,
    EXPIRY_DATE                    DATE,
    ANNUAL_PREMIUM                 NUMBER(20,4)
);

CREATE TABLE POLICY_INFORCE_F_HIST (
    POLICY_NUMBER                  VARCHAR2(30),
    VERSION_NUM                    NUMBER(5,0),
    EFFECTIVE_FROM                 DATE,
    EFFECTIVE_TO                   DATE
);

CREATE TABLE CLAIM_RESERVE_F (
    CLAIM_ID                       VARCHAR2(30),
    POLICY_NUMBER                  VARCHAR2(30),
    CLAIM_DATE                     DATE,
    RESERVE_AMT                    NUMBER(20,4)
);

CREATE TABLE UW_DECISION_F (
    APP_ID                         VARCHAR2(30),
    DECISION_DATE                  DATE,
    DECISION_CODE                  VARCHAR2(20)
);

CREATE TABLE PREMIUM_EARNED_F (
    POLICY_ID                      NUMBER(19,0),
    PERIOD_NAME                    VARCHAR2(30),
    EARNED_AMT                     NUMBER(20,4)
);

CREATE TABLE Z_CUSTOMER_DIM (
    CUSTOMER_ID                    VARCHAR2(30),
    EFFECTIVE_START_DATE           DATE,
    EFFECTIVE_END_DATE             DATE,
    CUSTOMER_NAME                  VARCHAR2(255)
);

CREATE TABLE POLICY_INFORCE_F_ARCH (
    POLICY_NUMBER                  VARCHAR2(30)
);
