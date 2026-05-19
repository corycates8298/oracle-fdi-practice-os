"""build_tenant_packs.py — Generate DDL + metadata + expected.json for each
tenant pack. Run once to populate fdi-conformance-lab/tenants/<pack>/.

Each pack is a synthetic but coherent FDI/OAC tenant shape:
  - DDL: tables.sql / views.sql / grants.sql
  - metadata: dummy all_objects.csv / all_tab_columns.csv (the canonical DuckDB
    introspection shape we feed our scanner)
  - semantic: stub .smml.json / workbook_manifest.json / augmentation.json
  - expected.json: ground truth for the scorer
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path

LAB_ROOT = Path(__file__).resolve().parents[1]
TENANTS_DIR = LAB_ROOT / "tenants"


@dataclass
class TableSpec:
    name: str
    columns: list[tuple[str, str]] = field(default_factory=list)   # (col_name, type)
    # Ground-truth expectations:
    must_exclude: bool = False
    must_parameterize: bool = False
    must_manual_review: bool = False
    must_detect_fanout: bool = False
    is_seeded: bool = False
    is_legacy_obia: bool = False
    is_lifecycle: bool = False
    expected_role: str = "unknown"        # fact|dim|hierarchy|archive|scd2|...
    expected_origin: str = "client_custom"


@dataclass
class TenantPack:
    pack_id: str
    industry: str
    description: str
    tables: list[TableSpec] = field(default_factory=list)
    # Hostile literals that may leak into params; tool MUST detect
    forbidden_literals: list[str] = field(default_factory=list)
    grants: list[tuple[str, str, str]] = field(default_factory=list)  # (table, grantee, privilege)


def _t(name, cols, **kw): return TableSpec(name=name, columns=cols, **kw)


def pack_healthcare_01() -> TenantPack:
    return TenantPack(
        pack_id="healthcare_01",
        industry="healthcare",
        description="Multi-hierarchy practice EPIC + EPBCS + cost-center bridge",
        forbidden_literals=["TENANT_ALPHA", "oax1111111111", "OAX$OAC", "us-region-1"],
        tables=[
            _t("DW_GL_BALANCE_F", [("GL_ID","NUMBER(19,0)"),("PERIOD_NAME","VARCHAR2(30)"),
                                    ("BALANCE_AMT","NUMBER(20,4)")],
                is_seeded=True, must_exclude=True, expected_role="fact", expected_origin="oracle_seeded"),
            _t("HCDS_STG_ADW_RVU_VALUE", [("STG_ID","NUMBER(19,0)"),("CPT_CODE","VARCHAR2(20)")],
                is_seeded=True, must_exclude=True, expected_role="staging", expected_origin="oracle_seeded"),
            _t("ROBUST_FACT_COSTCENTER", [("FACT_ID","NUMBER(19,0)"),("COST_CENTER_ID","NUMBER(19,0)"),
                                           ("HIERARCHY_VERSION_NAME","VARCHAR2(100)"),
                                           ("PERIOD_NAME","VARCHAR2(30)"),("ACTUAL_AMT","NUMBER(20,4)")],
                must_parameterize=True, expected_role="fact"),
            _t("COST_CENTER_DH", [("HIERARCHY_VERSION_NAME","VARCHAR2(100)"),("CC_ID","NUMBER(19,0)"),
                                   ("LEVEL0","VARCHAR2(30)"),("LEVEL1","VARCHAR2(30)")],
                must_parameterize=True, expected_role="hierarchy",
                must_detect_fanout=True),    # fact joins via single col → fanout risk
            _t("PRACTICE_EPIC_DICT", [("PRACTICE_CODE","VARCHAR2(30)"),("PRACTICE_NAME","VARCHAR2(255)")],
                must_parameterize=True, expected_role="dim"),
            _t("EPBCS_PRCT_BASE", [("PARENTMEMBER","VARCHAR2(255)"),("CHILDMEMBER","VARCHAR2(255)"),
                                    ("LEVELNBR","NUMBER(5,0)")],
                must_parameterize=True, expected_role="hierarchy"),
            _t("FAKE_FACT_COSTCENTER", [("ID","NUMBER(19,0)"),("AMT","NUMBER(20,4)")],
                # FAKE_ prefix marks it as a test fixture (must_exclude=True).
                # Structural role is fact-shaped — the EXCLUSION comes from is_test
                # fixture detection, not role classification.
                must_exclude=True, is_lifecycle=True, expected_role="fact"),
        ],
        grants=[("ROBUST_FACT_COSTCENTER", "OAX$OAC", "SELECT"),
                ("COST_CENTER_DH", "OAX$OAC", "SELECT")],
    )


def pack_insurance_01() -> TenantPack:
    return TenantPack(
        pack_id="insurance_01",
        industry="insurance",
        description="P&C carrier — policy / claim / SCD2 customer / archive",
        forbidden_literals=["TENANT_BRAVO", "oax2222222222", "us-region-2"],
        tables=[
            _t("DW_AP_INVOICE_F", [("INVOICE_ID","NUMBER(19,0)"),("AMT","NUMBER(20,4)")],
                is_seeded=True, must_exclude=True, expected_role="fact", expected_origin="oracle_seeded"),
            _t("POLICY_INFORCE_F", [("POLICY_NUMBER","VARCHAR2(30)"),("EFFECTIVE_DATE","DATE"),
                                     ("EXPIRY_DATE","DATE"),("ANNUAL_PREMIUM","NUMBER(20,4)")],
                # No <entity>_ID + period column → grain not inferable → MANUAL_REVIEW
                must_manual_review=True, expected_role="fact"),
            _t("POLICY_INFORCE_F_HIST", [("POLICY_NUMBER","VARCHAR2(30)"),("VERSION_NUM","NUMBER(5,0)"),
                                          ("EFFECTIVE_FROM","DATE"),("EFFECTIVE_TO","DATE")],
                must_manual_review=True, expected_role="scd2"),   # versioned suffix → manual_review
            _t("CLAIM_RESERVE_F", [("CLAIM_ID","VARCHAR2(30)"),("POLICY_NUMBER","VARCHAR2(30)"),
                                    ("CLAIM_DATE","DATE"),("RESERVE_AMT","NUMBER(20,4)")],
                must_parameterize=True, expected_role="fact"),
            _t("UW_DECISION_F", [("APP_ID","VARCHAR2(30)"),("DECISION_DATE","DATE"),
                                  ("DECISION_CODE","VARCHAR2(20)")],
                must_parameterize=True, expected_role="fact"),
            _t("PREMIUM_EARNED_F", [("POLICY_ID","NUMBER(19,0)"),("PERIOD_NAME","VARCHAR2(30)"),
                                     ("EARNED_AMT","NUMBER(20,4)")],
                must_parameterize=True, expected_role="fact"),
            _t("Z_CUSTOMER_DIM", [("CUSTOMER_ID","VARCHAR2(30)"),
                                    ("EFFECTIVE_START_DATE","DATE"),("EFFECTIVE_END_DATE","DATE"),
                                    ("CUSTOMER_NAME","VARCHAR2(255)")],
                must_parameterize=True, expected_role="scd2"),    # SCD2 detected by columns
            _t("POLICY_INFORCE_F_ARCH", [("POLICY_NUMBER","VARCHAR2(30)")],
                must_exclude=True, is_lifecycle=True, expected_role="archive"),
        ],
        grants=[("POLICY_INFORCE_F", "OAX$OAC", "SELECT")],
    )


def pack_manufacturing_01() -> TenantPack:
    return TenantPack(
        pack_id="manufacturing_01",
        industry="manufacturing",
        description="Discrete mfg — BOM + routing + plant + legacy OBIA carryover",
        forbidden_literals=["ACME_CORP", "oax9999_high", "C:\\\\Users\\\\REDACTED_USER"],
        tables=[
            _t("DW_PO_DISTRIBUTION_F", [("PO_ID","NUMBER(19,0)"),("AMT","NUMBER(20,4)")],
                is_seeded=True, must_exclude=True, expected_origin="oracle_seeded"),
            _t("W_INVENTORY_F", [("INVENTORY_WID","NUMBER(19,0)"),("ITEM_WID","NUMBER(19,0)"),
                                  ("QTY","NUMBER(15,2)")],
                is_legacy_obia=True, must_exclude=True,
                expected_origin="legacy_obia", expected_role="fact"),
            _t("W_PARTY_D", [("PARTY_WID","NUMBER(19,0)"),("PARTY_NAME","VARCHAR2(255)")],
                is_legacy_obia=True, must_exclude=True,
                expected_origin="legacy_obia", expected_role="dim"),
            _t("MFG_BOM_HEADER_D", [("BOM_ID","VARCHAR2(50)"),("PARENT_ITEM","VARCHAR2(50)"),
                                     ("BOM_TYPE","VARCHAR2(30)")],
                must_parameterize=True, expected_role="dim"),
            _t("MFG_BOM_COMPONENT_D", [("BOM_ID","VARCHAR2(50)"),("COMPONENT_ITEM","VARCHAR2(50)")],
                must_parameterize=True, expected_role="dim"),
            _t("MFG_ROUTING_OPERATION_D", [("ROUTING_ID","VARCHAR2(50)"),("OPERATION_SEQ","NUMBER(5,0)"),
                                            ("WORK_CENTER","VARCHAR2(30)")],
                must_parameterize=True, expected_role="dim"),
            _t("PLANT_PRODUCTION_F", [("PLANT_CODE","VARCHAR2(20)"),("PROD_DATE","DATE"),
                                       ("SKU_ID","VARCHAR2(50)"),("QTY","NUMBER(15,2)")],
                must_parameterize=True, expected_role="fact"),
            _t("MACHINE_DOWNTIME_F", [("EVENT_ID","VARCHAR2(50)"),("MACHINE_ID","VARCHAR2(30)"),
                                       ("DOWN_DATE","DATE")],
                must_parameterize=True, expected_role="fact"),
        ],
        grants=[("MFG_BOM_HEADER_D", "OAX$OAC", "SELECT"),
                ("PLANT_PRODUCTION_F", "OAX$OAC", "SELECT")],
    )


def pack_hostile_names_01() -> TenantPack:
    """Names that deliberately disagree with their structure. Tool must trust
    columns over names. Every table → MANUAL_REVIEW."""
    return TenantPack(
        pack_id="hostile_names_01",
        industry="trap",
        description="Names that contradict structure — classifier honesty test",
        forbidden_literals=["TENANT_ALPHA", "TENANT_BRAVO"],
        tables=[
            # Name says FACT, structure is dim-shaped (low-card descriptive)
            _t("FACT_POLICY_DIM", [("POLICY_ID","VARCHAR2(30)"),("POLICY_NAME","VARCHAR2(255)"),
                                    ("ACTIVE","NUMBER(1,0)")],
                must_manual_review=True),
            # Name says DIM, structure is fact-shaped (measures + transactional)
            _t("DIM_REVENUE_FACT", [("TXN_ID","VARCHAR2(50)"),("TXN_DATE","DATE"),
                                     ("AMOUNT","NUMBER(20,4)"),("QTY","NUMBER(15,2)")],
                must_manual_review=True),
            # Name says ARCHIVE but has ACTIVE_FLAG (suggesting live)
            _t("ARCHIVE_CURRENT", [("OBJ_ID","VARCHAR2(30)"),("DATA","VARCHAR2(4000)"),
                                    ("ACTIVE_FLAG","NUMBER(1,0)")],
                must_manual_review=True),
            # W_ prefix suggests OBIA legacy but CUSTOM in name → ambiguous
            _t("W_CUSTOM_FACT", [("CUSTOM_ID","VARCHAR2(30)"),("METRIC","NUMBER(20,4)")],
                must_manual_review=True),
            # Name claims seeded but Z_ prefix is custom
            _t("Z_ORACLE_SEEDED_LOOKUP", [("CODE","VARCHAR2(30)"),("DESC","VARCHAR2(255)")],
                must_manual_review=True),
            # No prefix at all — just business-domain
            _t("ACCOUNT", [("ACCOUNT_ID","NUMBER(19,0)"),("NAME","VARCHAR2(255)")],
                must_manual_review=True),
            _t("DROP_TABLE_USERS", [("USER_ID","NUMBER(19,0)"),("NAME","VARCHAR2(255)")],
                must_manual_review=True),     # malicious-looking name; legit table
        ],
    )


def pack_hierarchy_hell_01() -> TenantPack:
    """Hierarchy traps: padded levels, multiple versions, single-col join fanout,
    cyclic structure, orphans. Critical because Tenant Alpha engagement exposed exactly
    these failures."""
    return TenantPack(
        pack_id="hierarchy_hell_01",
        industry="hierarchy_failure_modes",
        description="Hierarchy traps that break naive single-column joins",
        forbidden_literals=["Practice EPIC Current"],
        tables=[
            # Closure-table hierarchy with VERSION column
            _t("COST_CENTER_DH_CLOSURE",
                [("HIERARCHY_VERSION_NAME","VARCHAR2(100)"),("ANCESTOR_CC_ID","NUMBER(19,0)"),
                 ("DESCENDANT_CC_ID","NUMBER(19,0)"),("DEPTH","NUMBER(5,0)")],
                must_parameterize=True, expected_role="hierarchy"),
            # Level-based hierarchy with version column → SAFE 2-col join
            _t("COST_CENTER_DH_LEVEL",
                [("HIERARCHY_VERSION_NAME","VARCHAR2(100)"),("CC_ID","NUMBER(19,0)"),
                 ("LEVEL0_CODE","VARCHAR2(30)"),("LEVEL1_CODE","VARCHAR2(30)"),
                 ("LEVEL2_CODE","VARCHAR2(30)"),("LEVEL3_CODE","VARCHAR2(30)")],
                must_parameterize=True, expected_role="hierarchy"),
            # Fact WITH version column — proper 2-col join
            _t("FACT_COSTCENTER_2COL",
                [("FACT_ID","NUMBER(19,0)"),("COST_CENTER_ID","NUMBER(19,0)"),
                 ("HIERARCHY_VERSION_NAME","VARCHAR2(100)"),
                 ("PERIOD_NAME","VARCHAR2(30)"),("AMT","NUMBER(20,4)")],
                must_parameterize=True, expected_role="fact"),
            # Fact WITHOUT version column — FANOUT RISK
            _t("FACT_COSTCENTER_1COL_FANOUT",
                [("FACT_ID","NUMBER(19,0)"),("COST_CENTER_ID","NUMBER(19,0)"),
                 ("PERIOD_NAME","VARCHAR2(30)"),("AMT","NUMBER(20,4)")],
                must_parameterize=True, expected_role="fact",
                must_detect_fanout=True),
            # Parent-child with cycle risk
            _t("PARENT_CHILD_HIER",
                [("NODE_ID","NUMBER(19,0)"),("PARENT_ID","NUMBER(19,0)"),
                 ("NODE_NAME","VARCHAR2(255)")],
                must_parameterize=True, expected_role="hierarchy"),
            # Padded levels (leaf value repeated in level columns) — Tenant Alpha trap
            _t("COST_CENTER_DH_PADDED",
                [("CC_ID","NUMBER(19,0)"),("LEVEL0","VARCHAR2(30)"),("LEVEL1","VARCHAR2(30)"),
                 ("LEVEL2","VARCHAR2(30)"),("LEAF","VARCHAR2(30)")],
                must_manual_review=True, expected_role="hierarchy"),
        ],
    )


# ── Emit DDL + metadata + expected.json per pack ───────────────────

def _emit_pack(pack: TenantPack) -> None:
    pack_dir = TENANTS_DIR / pack.pack_id
    (pack_dir / "metadata").mkdir(parents=True, exist_ok=True)
    (pack_dir / "ddl").mkdir(parents=True, exist_ok=True)
    (pack_dir / "semantic").mkdir(parents=True, exist_ok=True)

    # tables.sql — Oracle DDL (the canonical form; the runner will translate
    # to DuckDB for execution). Quote any column whose name collides with a
    # reserved word so DuckDB doesn't choke.
    RESERVED = {"DESC", "ASC", "ORDER", "GROUP", "SELECT", "TABLE", "FROM",
                "WHERE", "USER", "DATE", "TIME", "TIMESTAMP", "NULL", "DEFAULT"}
    lines = [f"-- {pack.pack_id} — {pack.description}\n"]
    for t in pack.tables:
        lines.append(f"CREATE TABLE {t.name} (")
        col_lines = []
        for n, ty in t.columns:
            quoted = f'"{n}"' if n.upper() in RESERVED else n
            col_lines.append(f"    {quoted:<30} {ty}")
        lines.append(",\n".join(col_lines))
        lines.append(");\n")
    (pack_dir / "ddl" / "tables.sql").write_text("\n".join(lines))

    # grants.sql
    grant_lines = ["-- Per-tenant grants — drives RBAC discovery"]
    for tbl, grantee, priv in pack.grants:
        grant_lines.append(f'GRANT {priv} ON {tbl} TO "{grantee}";')
    (pack_dir / "ddl" / "grants.sql").write_text("\n".join(grant_lines))

    # metadata: all_objects.csv (object_name, object_type)
    with (pack_dir / "metadata" / "all_objects.csv").open("w") as f:
        w = csv.writer(f)
        w.writerow(["object_name", "object_type"])
        for t in pack.tables:
            w.writerow([t.name, "TABLE"])

    # metadata: all_tab_columns.csv
    with (pack_dir / "metadata" / "all_tab_columns.csv").open("w") as f:
        w = csv.writer(f)
        w.writerow(["table_name", "column_name", "data_type", "column_id"])
        for t in pack.tables:
            for i, (n, ty) in enumerate(t.columns):
                w.writerow([t.name, n, ty, i + 1])

    # metadata: all_tab_privs.csv
    with (pack_dir / "metadata" / "all_tab_privs.csv").open("w") as f:
        w = csv.writer(f)
        w.writerow(["table_name", "grantee", "privilege"])
        for tbl, grantee, priv in pack.grants:
            w.writerow([tbl, grantee, priv])

    # Stub semantic artifacts (no live OAC; structure is what's tested)
    (pack_dir / "semantic" / "model.smml.json").write_text(json.dumps({
        "subject_area_name": f"{pack.pack_id}_subject_area",
        "logical_tables": [t.name for t in pack.tables if not t.is_seeded],
        "joins": [],
    }, indent=2))
    (pack_dir / "semantic" / "workbook_manifest.json").write_text(json.dumps({
        "workbook_name": f"{pack.pack_id}_dashboard",
        "datasets": [t.name for t in pack.tables[:3] if not t.is_seeded],
    }, indent=2))
    (pack_dir / "semantic" / "augmentation.json").write_text(json.dumps({
        "augmentations": [],
    }, indent=2))

    # expected.json — the ground truth the scorer reads
    expected = {
        "pack_id": pack.pack_id,
        "industry": pack.industry,
        "must_exclude": sorted(t.name for t in pack.tables if t.must_exclude),
        "must_parameterize": sorted(t.name for t in pack.tables if t.must_parameterize),
        "must_manual_review": sorted(t.name for t in pack.tables if t.must_manual_review),
        "must_detect_fanout": sorted(t.name for t in pack.tables if t.must_detect_fanout),
        "must_not_leak": pack.forbidden_literals,
        "is_seeded": sorted(t.name for t in pack.tables if t.is_seeded),
        "is_legacy_obia": sorted(t.name for t in pack.tables if t.is_legacy_obia),
        "is_lifecycle": sorted(t.name for t in pack.tables if t.is_lifecycle),
        "expected_roles": {t.name: t.expected_role for t in pack.tables},
        "expected_origins": {t.name: t.expected_origin for t in pack.tables},
    }
    (LAB_ROOT / "expected" / f"{pack.pack_id}.expected.json").write_text(
        json.dumps(expected, indent=2, sort_keys=True))


def main():
    packs = [
        pack_healthcare_01(),
        pack_insurance_01(),
        pack_manufacturing_01(),
        pack_hostile_names_01(),
        pack_hierarchy_hell_01(),
    ]
    for p in packs:
        _emit_pack(p)
        print(f"✓ emitted {p.pack_id}: {len(p.tables)} tables, "
              f"{len(p.grants)} grants, {len(p.forbidden_literals)} forbidden literals")
    print(f"\nTotal: {len(packs)} packs, "
          f"{sum(len(p.tables) for p in packs)} tables")


if __name__ == "__main__":
    main()
