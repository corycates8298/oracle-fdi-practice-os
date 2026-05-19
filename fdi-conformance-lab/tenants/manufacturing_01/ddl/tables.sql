-- manufacturing_01 — Discrete mfg — BOM + routing + plant + legacy OBIA carryover

CREATE TABLE DW_PO_DISTRIBUTION_F (
    PO_ID                          NUMBER(19,0),
    AMT                            NUMBER(20,4)
);

CREATE TABLE W_INVENTORY_F (
    INVENTORY_WID                  NUMBER(19,0),
    ITEM_WID                       NUMBER(19,0),
    QTY                            NUMBER(15,2)
);

CREATE TABLE W_PARTY_D (
    PARTY_WID                      NUMBER(19,0),
    PARTY_NAME                     VARCHAR2(255)
);

CREATE TABLE MFG_BOM_HEADER_D (
    BOM_ID                         VARCHAR2(50),
    PARENT_ITEM                    VARCHAR2(50),
    BOM_TYPE                       VARCHAR2(30)
);

CREATE TABLE MFG_BOM_COMPONENT_D (
    BOM_ID                         VARCHAR2(50),
    COMPONENT_ITEM                 VARCHAR2(50)
);

CREATE TABLE MFG_ROUTING_OPERATION_D (
    ROUTING_ID                     VARCHAR2(50),
    OPERATION_SEQ                  NUMBER(5,0),
    WORK_CENTER                    VARCHAR2(30)
);

CREATE TABLE PLANT_PRODUCTION_F (
    PLANT_CODE                     VARCHAR2(20),
    PROD_DATE                      DATE,
    SKU_ID                         VARCHAR2(50),
    QTY                            NUMBER(15,2)
);

CREATE TABLE MACHINE_DOWNTIME_F (
    EVENT_ID                       VARCHAR2(50),
    MACHINE_ID                     VARCHAR2(30),
    DOWN_DATE                      DATE
);
