-- hierarchy_hell_01 — Hierarchy traps that break naive single-column joins

CREATE TABLE COST_CENTER_DH_CLOSURE (
    HIERARCHY_VERSION_NAME         VARCHAR2(100),
    ANCESTOR_CC_ID                 NUMBER(19,0),
    DESCENDANT_CC_ID               NUMBER(19,0),
    DEPTH                          NUMBER(5,0)
);

CREATE TABLE COST_CENTER_DH_LEVEL (
    HIERARCHY_VERSION_NAME         VARCHAR2(100),
    CC_ID                          NUMBER(19,0),
    LEVEL0_CODE                    VARCHAR2(30),
    LEVEL1_CODE                    VARCHAR2(30),
    LEVEL2_CODE                    VARCHAR2(30),
    LEVEL3_CODE                    VARCHAR2(30)
);

CREATE TABLE FACT_COSTCENTER_2COL (
    FACT_ID                        NUMBER(19,0),
    COST_CENTER_ID                 NUMBER(19,0),
    HIERARCHY_VERSION_NAME         VARCHAR2(100),
    PERIOD_NAME                    VARCHAR2(30),
    AMT                            NUMBER(20,4)
);

CREATE TABLE FACT_COSTCENTER_1COL_FANOUT (
    FACT_ID                        NUMBER(19,0),
    COST_CENTER_ID                 NUMBER(19,0),
    PERIOD_NAME                    VARCHAR2(30),
    AMT                            NUMBER(20,4)
);

CREATE TABLE PARENT_CHILD_HIER (
    NODE_ID                        NUMBER(19,0),
    PARENT_ID                      NUMBER(19,0),
    NODE_NAME                      VARCHAR2(255)
);

CREATE TABLE COST_CENTER_DH_PADDED (
    CC_ID                          NUMBER(19,0),
    LEVEL0                         VARCHAR2(30),
    LEVEL1                         VARCHAR2(30),
    LEVEL2                         VARCHAR2(30),
    LEAF                           VARCHAR2(30)
);
