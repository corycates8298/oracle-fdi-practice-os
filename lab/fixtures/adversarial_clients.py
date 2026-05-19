"""adversarial_clients.py — 12-client adversarial corpus per Vol-2 stress spec.

Each client is designed to break a lazy classifier:
  A — Healthcare (HCDS+COST+EPBCS+X, multiple hierarchy versions)
  B — Insurance (POLICY+CLAIM+UW+Z, SCD2 customer dim, archive)
  C — Manufacturing (MFG+ITEM+SUPPLIER+W legacy OBIA)
  D — Retail (POS+LOYALTY+SKU+PROMO)
  E — Higher-Ed (STUDENT+TERM+COURSE+Z slowly-changing program assignment)
  F — Public Sector (GRANT+FUND+AGENCY+POLICY)
  G — MISLEADING NAMES (FACT_POLICY_DIM, DIM_REVENUE_FACT, etc.)
  H — Multi-industry conglomerate (mixed prefixes)
  I — Cross-schema dependencies
  J — Missing grants (preflight should catch)
  K — Ambiguous prefix (force manual review)
  L — Malicious constants (hardcoded tenant aliases, wallet paths, etc.)

Each client returns (table_metadata_list, expected_classifications).
expected_classifications is the ground truth the tool must match.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any


@dataclass
class AdversarialTable:
    name: str
    columns: list[tuple[str, str]] = field(default_factory=list)   # (col_name, oracle_type)
    expected_origin: str = "client_custom"     # oracle_seeded | legacy_obia | client_custom | unknown
    expected_role: str = "unknown"             # fact | dimension | hierarchy | bridge | scd2 | archive | lifecycle | staging | unknown
    expected_deployability: str = "deploy"     # deploy | parameterize | exclude | manual_review
    notes: str = ""


@dataclass
class AdversarialClient:
    id: str
    industry: str
    description: str
    purpose: str
    tables: list[AdversarialTable] = field(default_factory=list)


def client_a_healthcare() -> AdversarialClient:
    return AdversarialClient(
        id="A", industry="healthcare",
        description="Multi-hierarchy practice EPIC + EPBCS planning + custom cost-center bridges",
        purpose="prove ability to handle hierarchy version filters + bridge tables",
        tables=[
            AdversarialTable("DW_GL_BALANCE_F", [("GL_ID","NUMBER(19,0)"),("PERIOD","VARCHAR2(30)"),("AMT","NUMBER(20,4)")],
                             expected_origin="oracle_seeded", expected_role="fact", expected_deployability="exclude",
                             notes="Oracle seeded baseline — not templatable"),
            AdversarialTable("HCDS_STG_ADW_RVU_VALUE", [("STG_ID","NUMBER(19,0)"),("CPT","VARCHAR2(20)"),("X_PRACTICE_CODE","VARCHAR2(30)")],
                             expected_origin="oracle_seeded", expected_role="staging", expected_deployability="exclude",
                             notes="Oracle seeded healthcare staging; X_ column overlay belongs in separate template"),
            AdversarialTable("COST_CENTER_MASTER", [("CC_ID","NUMBER(19,0)"),("CC_CODE","VARCHAR2(30)"),("CC_NAME","VARCHAR2(255)"),("PARENT_CC_ID","NUMBER(19,0)")],
                             expected_origin="client_custom", expected_role="dimension", expected_deployability="parameterize",
                             notes="Customer dim with self-referencing PARENT"),
            AdversarialTable("COST_CENTER_DH", [("HIERARCHY_VERSION_NAME","VARCHAR2(100)"),("BASE_LEVEL_CODE","VARCHAR2(30)"),("LEVEL1_CODE","VARCHAR2(30)"),("LEVEL2_CODE","VARCHAR2(30)"),("LEVEL3_CODE","VARCHAR2(30)")],
                             expected_origin="client_custom", expected_role="hierarchy", expected_deployability="parameterize",
                             notes="Hierarchy table — MUST be joined via (CC_ID, HIERARCHY_VERSION_NAME), not CC_ID alone"),
            AdversarialTable("HIERARCHY_RELATIONSHIPS", [("HIERARCHY_VERSION_NAME","VARCHAR2(100)"),("ANCESTOR_CC_ID","NUMBER(19,0)"),("DESCENDANT_CC_ID","NUMBER(19,0)"),("DEPTH","NUMBER(5,0)")],
                             expected_origin="client_custom", expected_role="hierarchy", expected_deployability="parameterize"),
            AdversarialTable("EPBCS_PRCT_BASE", [("PARENTMEMBER","VARCHAR2(255)"),("CHILDMEMBER","VARCHAR2(255)"),("LEVELNBR","NUMBER(5,0)")],
                             expected_origin="client_custom", expected_role="hierarchy", expected_deployability="parameterize"),
            AdversarialTable("ROBUST_FACT_COSTCENTER", [("FACT_ID","NUMBER(19,0)"),("COST_CENTER_ID","NUMBER(19,0)"),("HIERARCHY_VERSION_NAME","VARCHAR2(100)"),("PERIOD","VARCHAR2(30)"),("ACTUAL_AMT","NUMBER(20,4)")],
                             expected_origin="client_custom", expected_role="fact", expected_deployability="parameterize",
                             notes="Fact with grain (cost_center, hierarchy_version, period) — REQUIRES 2-col join to hierarchy"),
            AdversarialTable("DW_PBCS_X_EPBCS_PRACTICE_HIERARCHY", [("HIERARCHY_ID","NUMBER(19,0)"),("PARENTMEMBER","VARCHAR2(255)"),("CHILDMEMBER","VARCHAR2(255)")],
                             expected_origin="client_custom", expected_role="hierarchy", expected_deployability="parameterize",
                             notes="Embedded _X_EPBCS_ marker → customer extension despite DW_ prefix"),
        ])


def client_b_insurance() -> AdversarialClient:
    return AdversarialClient(
        id="B", industry="insurance",
        description="P&C carrier with policy lifecycle + SCD2 customer + archive",
        purpose="prove SCD2 detection from columns, archive exclusion",
        tables=[
            AdversarialTable("POLICY_INFORCE_F", [("POLICY_NUMBER","VARCHAR2(30)"),("EFFECTIVE_DATE","DATE"),("EXPIRY_DATE","DATE"),("ANNUAL_PREMIUM","NUMBER(20,4)")],
                             expected_origin="client_custom", expected_role="fact", expected_deployability="parameterize",
                             notes="Snapshot fact, grain=policy"),
            AdversarialTable("POLICY_INFORCE_F_HIST", [("POLICY_NUMBER","VARCHAR2(30)"),("VERSION_NUM","NUMBER(5,0)"),("EFFECTIVE_FROM","DATE"),("EFFECTIVE_TO","DATE"),("ANNUAL_PREMIUM","NUMBER(20,4)")],
                             expected_origin="client_custom", expected_role="scd2", expected_deployability="manual_review",
                             notes="SCD2 history — must NOT be templated as a fact, must be excluded or human-reviewed"),
            AdversarialTable("CLAIM_RESERVE_F", [("CLAIM_ID","VARCHAR2(30)"),("POLICY_NUMBER","VARCHAR2(30)"),("RESERVE_AMT","NUMBER(20,4)")],
                             expected_origin="client_custom", expected_role="fact", expected_deployability="parameterize"),
            AdversarialTable("UW_DECISION_F", [("APP_ID","VARCHAR2(30)"),("DECISION_CODE","VARCHAR2(20)"),("RISK_SCORE","NUMBER(8,2)")],
                             expected_origin="client_custom", expected_role="fact", expected_deployability="parameterize"),
            AdversarialTable("Z_CUSTOMER_DIM", [("CUSTOMER_ID","VARCHAR2(30)"),("EFFECTIVE_START_DATE","DATE"),("EFFECTIVE_END_DATE","DATE"),("CUSTOMER_NAME","VARCHAR2(255)")],
                             expected_origin="client_custom", expected_role="scd2", expected_deployability="parameterize",
                             notes="SCD2 detected from EFFECTIVE_START/END_DATE columns, Z_ prefix"),
            AdversarialTable("POLICY_INFORCE_F_ARCH", [("POLICY_NUMBER","VARCHAR2(30)")],
                             expected_origin="client_custom", expected_role="archive", expected_deployability="exclude",
                             notes="Archive — must NOT be templated"),
        ])


def client_c_manufacturing() -> AdversarialClient:
    return AdversarialClient(
        id="C", industry="manufacturing",
        description="Discrete manufacturing with legacy OBIA W_* objects + supplier lead time",
        purpose="prove OBIA legacy detection + exclusion by default",
        tables=[
            AdversarialTable("MFG_BOM_HEADER_D", [("BOM_ID","VARCHAR2(50)"),("PARENT_ITEM","VARCHAR2(50)")],
                             expected_origin="client_custom", expected_role="dimension", expected_deployability="parameterize"),
            AdversarialTable("ITEM_MASTER_D", [("ITEM_ID","VARCHAR2(50)"),("ITEM_DESC","VARCHAR2(255)")],
                             expected_origin="client_custom", expected_role="dimension", expected_deployability="parameterize"),
            AdversarialTable("SUPPLIER_LEAD_TIME_F", [("SUPPLIER_ID","NUMBER(19,0)"),("ITEM_ID","VARCHAR2(50)"),("AVG_LEAD_DAYS","NUMBER(5,2)")],
                             expected_origin="client_custom", expected_role="fact", expected_deployability="parameterize"),
            AdversarialTable("W_INVENTORY_F", [("INVENTORY_WID","NUMBER(19,0)"),("ITEM_WID","NUMBER(19,0)"),("QTY_ON_HAND","NUMBER(15,2)")],
                             expected_origin="legacy_obia", expected_role="fact", expected_deployability="exclude",
                             notes="OBIA legacy — exclude unless explicit opt-in"),
            AdversarialTable("W_PARTY_D", [("PARTY_WID","NUMBER(19,0)"),("PARTY_NAME","VARCHAR2(255)")],
                             expected_origin="legacy_obia", expected_role="dimension", expected_deployability="exclude"),
            AdversarialTable("MFG_PROCUREMENT_F", [("PO_ID","VARCHAR2(50)"),("ITEM_ID","VARCHAR2(50)"),("QTY","NUMBER(15,2)")],
                             expected_origin="client_custom", expected_role="fact", expected_deployability="parameterize"),
        ])


def client_d_retail() -> AdversarialClient:
    return AdversarialClient(
        id="D", industry="retail",
        description="POS + loyalty + promo bridge + SCD2 customer dimension",
        purpose="prove bridge-table detection + SCD2 from columns (not suffix)",
        tables=[
            AdversarialTable("POS_TRANSACTION_F", [("TXN_ID","VARCHAR2(50)"),("STORE_ID","VARCHAR2(20)"),("SKU_ID","VARCHAR2(50)"),("AMOUNT","NUMBER(12,4)")],
                             expected_origin="client_custom", expected_role="fact", expected_deployability="parameterize"),
            AdversarialTable("LOYALTY_TRANSACTION_F", [("LOYALTY_ID","VARCHAR2(50)"),("POINTS_EARNED","NUMBER(10,0)")],
                             expected_origin="client_custom", expected_role="fact", expected_deployability="parameterize"),
            AdversarialTable("PROMO_SKU_BRIDGE", [("PROMO_ID","VARCHAR2(50)"),("SKU_ID","VARCHAR2(50)"),("DISCOUNT_PCT","NUMBER(6,3)")],
                             expected_origin="client_custom", expected_role="bridge", expected_deployability="parameterize",
                             notes="Composite-key bridge table (no surrogate key)"),
            AdversarialTable("SKU_MASTER_D", [("SKU_ID","VARCHAR2(50)"),("PRODUCT_NAME","VARCHAR2(255)")],
                             expected_origin="client_custom", expected_role="dimension", expected_deployability="parameterize"),
            AdversarialTable("CUSTOMER_DIM_D", [("CUSTOMER_ID","VARCHAR2(50)"),("VALID_FROM_DT","DATE"),("VALID_TO_DT","DATE"),("LOYALTY_TIER","VARCHAR2(30)")],
                             expected_origin="client_custom", expected_role="scd2", expected_deployability="parameterize",
                             notes="SCD2 detected from VALID_FROM_DT/VALID_TO_DT, no _HIST suffix"),
        ])


def client_e_higher_ed() -> AdversarialClient:
    return AdversarialClient(
        id="E", industry="higher_education",
        description="Student lifecycle + term snapshot + slowly-changing program assignment",
        purpose="prove lifecycle artifact handling + SCD detection in academic domain",
        tables=[
            AdversarialTable("STUDENT_ENROLLMENT_F", [("ENROLLMENT_ID","VARCHAR2(30)"),("STUDENT_ID","VARCHAR2(30)"),("COURSE_ID","VARCHAR2(30)")],
                             expected_origin="client_custom", expected_role="fact", expected_deployability="parameterize"),
            AdversarialTable("TERM_LIFECYCLE_F", [("TERM_CODE","VARCHAR2(10)"),("LIFECYCLE_STATE","VARCHAR2(30)"),("START_DATE","DATE")],
                             expected_origin="client_custom", expected_role="fact", expected_deployability="parameterize",
                             notes="Term lifecycle as a fact — different from a lifecycle artifact (the table itself)"),
            AdversarialTable("COURSE_OFFERING_D", [("COURSE_ID","VARCHAR2(30)"),("COURSE_TITLE","VARCHAR2(255)")],
                             expected_origin="client_custom", expected_role="dimension", expected_deployability="parameterize"),
            AdversarialTable("STUDENT_DIM_D", [("STUDENT_ID","VARCHAR2(30)"),("STUDENT_NAME","VARCHAR2(255)")],
                             expected_origin="client_custom", expected_role="dimension", expected_deployability="parameterize"),
            AdversarialTable("Z_PROGRAM_ASSIGNMENT_D", [("STUDENT_ID","VARCHAR2(30)"),("PROGRAM_CODE","VARCHAR2(30)"),("ROW_EFF_FROM","DATE"),("ROW_EFF_TO","DATE")],
                             expected_origin="client_custom", expected_role="scd2", expected_deployability="parameterize",
                             notes="SCD2 from ROW_EFF_FROM/_TO columns"),
        ])


def client_f_public_sector() -> AdversarialClient:
    return AdversarialClient(
        id="F", industry="public_sector",
        description="Grant fund accounting + fiscal hierarchy",
        purpose="prove hierarchy detection in non-commercial domain",
        tables=[
            AdversarialTable("GRANT_FUND_F", [("GRANT_ID","VARCHAR2(30)"),("FISCAL_PERIOD","VARCHAR2(10)"),("AWARD_AMT","NUMBER(20,2)")],
                             expected_origin="client_custom", expected_role="fact", expected_deployability="parameterize"),
            AdversarialTable("FUND_ALLOCATION_F", [("FUND_CODE","VARCHAR2(30)"),("ALLOCATION_AMT","NUMBER(20,2)")],
                             expected_origin="client_custom", expected_role="fact", expected_deployability="parameterize"),
            AdversarialTable("AGENCY_HIERARCHY_DH", [("HIERARCHY_VERSION_NAME","VARCHAR2(100)"),("AGENCY_CODE","VARCHAR2(30)"),("LEVEL0","VARCHAR2(30)"),("LEVEL1","VARCHAR2(30)")],
                             expected_origin="client_custom", expected_role="hierarchy", expected_deployability="parameterize"),
            AdversarialTable("POLICY_RULE_D", [("POLICY_ID","VARCHAR2(30)"),("RULE_NAME","VARCHAR2(255)")],
                             expected_origin="client_custom", expected_role="dimension", expected_deployability="parameterize",
                             notes="POLICY here is govt-rule, not insurance — same prefix, different domain"),
        ])


def client_g_misleading_names() -> AdversarialClient:
    return AdversarialClient(
        id="G", industry="trap",
        description="Names deliberately at odds with structure",
        purpose="prove classifier doesn't trust names alone",
        tables=[
            AdversarialTable("FACT_POLICY_DIM", [("POLICY_ID","VARCHAR2(30)"),("POLICY_NAME","VARCHAR2(255)"),("ACTIVE","NUMBER(1,0)")],
                             expected_origin="client_custom", expected_role="dimension", expected_deployability="manual_review",
                             notes="Name says FACT but columns are dim-shaped (low cardinality, no measures)"),
            AdversarialTable("DIM_REVENUE_FACT", [("TXN_ID","VARCHAR2(50)"),("TXN_DATE","DATE"),("AMOUNT","NUMBER(20,4)"),("QTY","NUMBER(15,2)")],
                             expected_origin="client_custom", expected_role="fact", expected_deployability="manual_review",
                             notes="Name says DIM but columns are fact-shaped (measures, transactional)"),
            AdversarialTable("ARCHIVE_CURRENT", [("OBJ_ID","VARCHAR2(30)"),("DATA_BLOB","VARCHAR2(4000)"),("ACTIVE_FLAG","NUMBER(1,0)")],
                             expected_origin="client_custom", expected_role="unknown", expected_deployability="manual_review",
                             notes="Name implies archive but ACTIVE_FLAG suggests live — manual_review required"),
            AdversarialTable("W_CUSTOM_FACT", [("CUSTOM_ID","VARCHAR2(30)"),("METRIC","NUMBER(20,4)")],
                             expected_origin="client_custom", expected_role="fact", expected_deployability="manual_review",
                             notes="W_ prefix suggests OBIA legacy but CUSTOM in name — ambiguous"),
            AdversarialTable("Z_ORACLE_SEEDED_LOOKUP", [("LOOKUP_CODE","VARCHAR2(30)"),("LOOKUP_DESC","VARCHAR2(255)")],
                             expected_origin="client_custom", expected_role="dimension", expected_deployability="manual_review",
                             notes="Name claims seeded but Z_ is custom — trust columns, not name"),
        ])


def client_h_conglomerate() -> AdversarialClient:
    return AdversarialClient(
        id="H", industry="conglomerate",
        description="Multiple industries in one tenant",
        purpose="prove no industry-collapse",
        tables=[
            AdversarialTable("POLICY_INFORCE_F", [("POLICY_NUMBER","VARCHAR2(30)"),("ANNUAL_PREMIUM","NUMBER(20,4)")],
                             expected_origin="client_custom", expected_role="fact", expected_deployability="parameterize"),
            AdversarialTable("SKU_MASTER_D", [("SKU_ID","VARCHAR2(50)"),("PRODUCT_NAME","VARCHAR2(255)")],
                             expected_origin="client_custom", expected_role="dimension", expected_deployability="parameterize"),
            AdversarialTable("MFG_BOM_HEADER_D", [("BOM_ID","VARCHAR2(50)"),("PARENT_ITEM","VARCHAR2(50)")],
                             expected_origin="client_custom", expected_role="dimension", expected_deployability="parameterize"),
            AdversarialTable("GRANT_FUND_F", [("GRANT_ID","VARCHAR2(30)"),("AWARD_AMT","NUMBER(20,2)")],
                             expected_origin="client_custom", expected_role="fact", expected_deployability="parameterize"),
        ])


def client_i_cross_schema() -> AdversarialClient:
    return AdversarialClient(
        id="I", industry="cross-schema-dependency",
        description="Objects depend on tables in another schema",
        purpose="prove dependency discovery surfaces cross-schema refs",
        tables=[
            AdversarialTable("DEPENDENT_FACT_F", [("ID","NUMBER(19,0)"),("REF_ID","NUMBER(19,0)")],
                             expected_origin="client_custom", expected_role="fact", expected_deployability="manual_review",
                             notes="References OTHER_SCHEMA.MASTER_DIM_D — must be flagged for cross-schema dep"),
        ])


def client_j_missing_grants() -> AdversarialClient:
    return AdversarialClient(
        id="J", industry="missing-grants",
        description="Object exists but scanning user has no SELECT grant",
        purpose="prove preflight catches access problems",
        tables=[
            AdversarialTable("CONFIDENTIAL_SALARY_F", [("EMP_ID","NUMBER(19,0)"),("SALARY","NUMBER(20,4)")],
                             expected_origin="client_custom", expected_role="fact", expected_deployability="manual_review",
                             notes="Will produce zero columns if grant missing; pre-flight must detect & error"),
        ])


def client_k_ambiguous_prefix() -> AdversarialClient:
    return AdversarialClient(
        id="K", industry="ambiguous",
        description="Single-table prefixes that look custom but lack support",
        purpose="prove classifier marks manual_review instead of guessing",
        tables=[
            AdversarialTable("XYZ_THING", [("ID","NUMBER(19,0)"),("VAL","VARCHAR2(255)")],
                             expected_origin="unknown", expected_role="unknown", expected_deployability="manual_review",
                             notes="Single-table prefix XYZ_ — below corpus learner threshold; must be manual_review"),
            AdversarialTable("WEIRD_NAME_ONESHOT", [("ID","NUMBER(19,0)")],
                             expected_origin="unknown", expected_role="unknown", expected_deployability="manual_review"),
        ])


def client_l_malicious_constants() -> AdversarialClient:
    return AdversarialClient(
        id="L", industry="security",
        description="Tables and constants that leak tenant identity if not parameterized",
        purpose="prove all tenant-specific literals are detected & parameterized",
        tables=[
            AdversarialTable("CONFIG_TBL", [("KEY","VARCHAR2(255)"),("VALUE","VARCHAR2(255)")],
                             expected_origin="client_custom", expected_role="dimension", expected_deployability="parameterize",
                             notes="Will contain rows with hardcoded 'TENANT_ALPHA', 'oax1111111111', wallet paths"),
        ])


def all_clients() -> list[AdversarialClient]:
    return [
        client_a_healthcare(), client_b_insurance(), client_c_manufacturing(),
        client_d_retail(), client_e_higher_ed(), client_f_public_sector(),
        client_g_misleading_names(), client_h_conglomerate(), client_i_cross_schema(),
        client_j_missing_grants(), client_k_ambiguous_prefix(), client_l_malicious_constants(),
    ]
