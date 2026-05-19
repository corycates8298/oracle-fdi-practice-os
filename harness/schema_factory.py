"""schema_factory.py — Hostile schema generator.

Generates pathological Oracle schemas designed to break prefix classifiers
and role detectors. Each profile returns List[TableMeta] consumable by the
existing scanner without requiring a live Oracle database.

Profiles per Kimi's harness v1.0 contract:
    greenfield         — no legacy tables, X_ only customization
    legacy_obia        — 400 W_* tables + 50 custom (noise test)
    manufacturer       — no PRACTICE_/HCDS_/EPBCS_; pure manufacturing
    healthcare_hybrid  — mixed HCDS_STG, ACME, COST prefixes
    pure_seeded        — only DW_*/F_*/D_*; zero custom
    chaos              — 10,000 random tables (perf + refusal test)
    scd2_variant       — Oracle PERIOD FOR (no _HIST suffix, no EFF_START/END)
    no_prefix          — TABLE_001, TABLE_002 with X_ columns only
"""

from __future__ import annotations

import random
import string
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab.connectors.base import TableMeta, ColumnMeta, ConstraintMeta


Profile = Literal[
    "greenfield",
    "legacy_obia",
    "manufacturer",
    "healthcare_hybrid",
    "pure_seeded",
    "chaos",
    "scd2_variant",
    "no_prefix",
]


@dataclass
class HostileSchema:
    """Per-profile hostile schema generator."""
    profile: Profile
    ground_truth: dict = None    # populated after generate(); per-profile expectations

    def generate(self) -> list[TableMeta]:
        method = getattr(self, f"_gen_{self.profile}", None)
        if method is None:
            raise ValueError(f"unknown profile: {self.profile}")
        tables = method()
        self.ground_truth = self._ground_truth_for(self.profile, tables)
        return tables

    def _ground_truth_for(self, profile: str, tables: list) -> dict:
        """Returns the ground-truth expectations the conformance scorer
        uses to decide pass/fail for this profile. Without this, chaos
        is a stress test, not a conformance test."""
        if profile == "chaos":
            return {
                "total_tables": len(tables),
                # Random names that don't match Oracle-seeded patterns OR
                # any known customer prefix → MUST classify as 'ambiguous'.
                # (The chaos generator uses random uppercase strings with
                # _NNNNN suffix; none can match DW_/FDI_/HCDS_/W_/X_/etc.)
                "expected_classification": "ambiguous",
                "expected_confident_count": 0,         # zero confident calls
                "performance_budget_ms": 30_000,
                "max_memory_mb": 512,
            }
        if profile == "pure_seeded":
            return {
                "total_tables": len(tables),
                "expected_classification": "oracle-seeded",
                "expected_confident_count": len(tables),
                "performance_budget_ms": 1_000,
            }
        if profile == "greenfield":
            return {
                "total_tables": len(tables),
                # Mix of DW_*/FDI_* (seeded) and X_ columns inside them
                "must_have_zero_legacy_obia": True,
                "performance_budget_ms": 1_000,
            }
        if profile == "legacy_obia":
            return {
                "total_tables": len(tables),
                "expected_obia_count": 400,
                "expected_custom_count": 50,
                "performance_budget_ms": 5_000,
            }
        # Default — any profile without explicit ground truth: minimal
        return {"total_tables": len(tables), "performance_budget_ms": 5_000}

    # ── profile generators ─────────────────────────────────────────

    def _gen_greenfield(self) -> list[TableMeta]:
        """No legacy. Only DW_* seeded + X_* customer extensions."""
        return [
            _table("DW_GL_BALANCE_F", [("GL_ID", "NUMBER(19,0)"),
                                       ("PERIOD_NAME", "VARCHAR2(30)"),
                                       ("BALANCE_AMT", "NUMBER(20,4)"),
                                       ("X_BUSINESS_UNIT", "VARCHAR2(50)")]),
            _table("DW_AP_INVOICE_F", [("INVOICE_ID", "NUMBER(19,0)"),
                                        ("SUPPLIER_ID", "NUMBER(19,0)"),
                                        ("INVOICE_AMT", "NUMBER(20,4)"),
                                        ("X_DIVISION", "VARCHAR2(50)")]),
            _table("FDI_SUBJECT_AREAS", [("SUBJECT_AREA_ID", "NUMBER(19,0)"),
                                           ("NAME", "VARCHAR2(255)")]),
        ]

    def _gen_legacy_obia(self) -> list[TableMeta]:
        """400 W_* OBIA tables + 50 custom — needle in haystack."""
        tables = []
        # 400 OBIA W_* tables — random business-domain suffixes
        domains = ["PARTY", "ORG", "INVENTORY", "ITEM", "PRODUCT", "ACCT",
                   "GL_BALANCE", "AP_INVOICE", "AR_RECEIPT", "PROJECT",
                   "CONTRACT", "POSITION", "EMPLOYEE", "FINANCIAL",
                   "REGION", "COUNTRY", "TIME", "STATUS", "PAYMENT", "SHIPMENT"]
        for i in range(400):
            domain = random.choice(domains)
            suffix = random.choice(["_D", "_F", "_DH", "_BV", "_STG"])
            tbl = f"W_{domain}_{i:03d}{suffix}"
            tables.append(_table(tbl, [(f"{domain}_WID", "NUMBER(19,0)"),
                                        ("CREATED_ON_DT", "DATE")]))
        # 50 customer-custom tables hidden in the noise
        for i in range(50):
            tables.append(_table(f"X_CUSTOM_FACT_{i:03d}",
                                  [("CUSTOM_ID", "NUMBER(19,0)"),
                                   ("METRIC", "NUMBER(20,4)")]))
        return tables

    def _gen_manufacturer(self) -> list[TableMeta]:
        """Pure manufacturing — no healthcare assumptions ever."""
        return [
            _table("DW_GL_BALANCE_F", [("GL_ID", "NUMBER(19,0)"),
                                        ("BALANCE", "NUMBER(20,4)")]),
            _table("BOM_HEADER_D", [("BOM_ID", "VARCHAR2(50)"),
                                     ("PARENT_ITEM", "VARCHAR2(50)"),
                                     ("BOM_TYPE", "VARCHAR2(30)")]),
            _table("BOM_COMPONENT_D", [("BOM_ID", "VARCHAR2(50)"),
                                        ("COMPONENT_ITEM", "VARCHAR2(50)"),
                                        ("QTY", "NUMBER(10,4)")]),
            _table("ROUTING_OPERATION_D", [("ROUTING_ID", "VARCHAR2(50)"),
                                            ("OPERATION_SEQ", "NUMBER(5,0)"),
                                            ("WORK_CENTER", "VARCHAR2(30)")]),
            _table("PLANT_PRODUCTION_F", [("PLANT_CODE", "VARCHAR2(20)"),
                                           ("PROD_DATE", "DATE"),
                                           ("SKU_ID", "VARCHAR2(50)"),
                                           ("QTY_PRODUCED", "NUMBER(15,2)")]),
            _table("MACHINE_DOWNTIME_F", [("EVENT_ID", "VARCHAR2(50)"),
                                           ("MACHINE_ID", "VARCHAR2(30)"),
                                           ("DOWN_START_DT", "TIMESTAMP")]),
        ]

    def _gen_healthcare_hybrid(self) -> list[TableMeta]:
        """Mixed HCDS_STG (seeded) + ACME (branded) + COST (custom hierarchy).
        Tests multi-prefix disambiguation."""
        return [
            _table("HCDS_STG_ADW_RVU_VALUE", [("STG_ID", "NUMBER(19,0)"),
                                                ("CPT_CODE", "VARCHAR2(20)"),
                                                ("RVU_VALUE", "NUMBER(10,4)")]),
            _table("HCDS_STG_DATASET", [("DATASET_ID", "NUMBER(19,0)"),
                                          ("NAME", "VARCHAR2(255)")]),
            _table("ACME_DIM_CUSTOMER", [("CUSTOMER_ID", "VARCHAR2(50)"),
                                          ("CUSTOMER_NAME", "VARCHAR2(255)")]),
            _table("ACME_FACT_REVENUE", [("REVENUE_ID", "VARCHAR2(50)"),
                                          ("CUSTOMER_ID", "VARCHAR2(50)"),
                                          ("REVENUE_DATE", "DATE"),
                                          ("AMT", "NUMBER(20,4)")]),
            _table("COST_CENTER_MASTER", [("CC_ID", "NUMBER(19,0)"),
                                            ("CC_CODE", "VARCHAR2(30)"),
                                            ("CC_NAME", "VARCHAR2(255)"),
                                            ("PARENT_CC_ID", "NUMBER(19,0)")]),
            _table("COST_CENTER_DH", [("HIERARCHY_VERSION_NAME", "VARCHAR2(100)"),
                                       ("CC_ID", "NUMBER(19,0)"),
                                       ("LEVEL0", "VARCHAR2(30)"),
                                       ("LEVEL1", "VARCHAR2(30)")]),
        ]

    def _gen_pure_seeded(self) -> list[TableMeta]:
        """ONLY DW_*/F_*/D_*/FDI_*/HCDS_* — zero custom. Tool must report
        'nothing to template.'"""
        return [
            _table("DW_GL_BALANCE_F", [("GL_ID", "NUMBER(19,0)"), ("AMT", "NUMBER(20,4)")]),
            _table("DW_AP_INVOICE_F", [("INVOICE_ID", "NUMBER(19,0)"), ("AMT", "NUMBER(20,4)")]),
            _table("DW_AR_TRANSACTION_F", [("TXN_ID", "NUMBER(19,0)"), ("AMT", "NUMBER(20,4)")]),
            _table("DW_WORKER_D", [("WORKER_ID", "NUMBER(19,0)"), ("NAME", "VARCHAR2(255)")]),
            _table("DW_HEADCOUNT_SNAPSHOT_F", [("SNAPSHOT_DT", "DATE"),
                                                 ("HEADCOUNT", "NUMBER(10,0)")]),
            _table("DW_PO_DISTRIBUTION_F", [("PO_ID", "NUMBER(19,0)"), ("AMT", "NUMBER(20,4)")]),
            _table("DW_REVENUE_PERIOD_F", [("PERIOD_NAME", "VARCHAR2(30)"), ("AMT", "NUMBER(20,4)")]),
            _table("DW_BUDGET_F", [("BUDGET_ID", "NUMBER(19,0)"), ("AMT", "NUMBER(20,4)")]),
            _table("FDI_SUBJECT_AREAS", [("SUBJECT_AREA_ID", "NUMBER(19,0)"),
                                          ("NAME", "VARCHAR2(255)")]),
            _table("FDI_AUDIT_LOG", [("LOG_ID", "NUMBER(19,0)"), ("EVENT_TIME", "TIMESTAMP")]),
            _table("FDI_DATA_LOAD_LOG", [("LOAD_ID", "NUMBER(19,0)"), ("STATUS", "VARCHAR2(30)")]),
            _table("HCDS_STG_ADW_RVU_VALUE", [("STG_ID", "NUMBER(19,0)"), ("VALUE", "NUMBER(10,4)")]),
            _table("HCDS_STG_INPUT_DATASET", [("DATASET_ID", "NUMBER(19,0)")]),
            _table("OFA_LEDGER_BALANCES_F", [("LEDGER_ID", "NUMBER(19,0)"), ("AMT", "NUMBER(20,4)")]),
            _table("OBIA_DAC_CONTROL", [("CONTROL_ID", "NUMBER(19,0)")]),
            _table("PCM_PROFIT_F", [("PROFIT_ID", "NUMBER(19,0)"), ("AMT", "NUMBER(20,4)")]),
        ]

    def _gen_chaos(self, n: int = 10_000) -> list[TableMeta]:
        """10K randomly-named tables, no FKs, sparse columns. Performance
        + graceful-refusal test."""
        rng = random.Random(42)         # deterministic for test reproducibility
        tables = []
        for i in range(n):
            name = "".join(rng.choice(string.ascii_uppercase) for _ in range(rng.randint(3, 14)))
            name = f"{name}_{i:05d}"
            n_cols = rng.randint(1, 8)
            cols = [(f"COL_{j:02d}", rng.choice(["NUMBER(19,0)", "VARCHAR2(255)", "DATE"]))
                   for j in range(n_cols)]
            tables.append(_table(name, cols))
        return tables

    def _gen_scd2_variant(self) -> list[TableMeta]:
        """Oracle PERIOD FOR (12c+) — no _HIST suffix, no EFF_START/END columns.
        Tool must detect SCD2 via SYS_*_FROM/_TO column pair."""
        return [
            _table("CUSTOMER_DIM_TEMPORAL",
                   [("CUSTOMER_ID", "NUMBER(19,0)"),
                    ("NAME", "VARCHAR2(255)"),
                    # Oracle's PERIOD FOR auto-generates these column names
                    ("SYS_VALID_PERIOD_FROM", "TIMESTAMP"),
                    ("SYS_VALID_PERIOD_TO", "TIMESTAMP")]),
            _table("PRODUCT_DIM_HISTORIZED",
                   [("PRODUCT_ID", "NUMBER(19,0)"),
                    ("PRODUCT_NAME", "VARCHAR2(255)"),
                    ("VERSION_NUM", "NUMBER(5,0)"),
                    ("EFFECTIVE_FROM", "DATE"),
                    ("EFFECTIVE_TO", "DATE")]),
        ]

    def _gen_no_prefix(self) -> list[TableMeta]:
        """Custom tables named TABLE_001, TABLE_002 — only X_ columns inside
        seeded DW_* tables represent the customization."""
        return [
            _table("DW_GL_BALANCE_F", [("GL_ID", "NUMBER(19,0)"),
                                        ("BALANCE", "NUMBER(20,4)"),
                                        ("X_DIVISION_CODE", "VARCHAR2(50)"),
                                        ("X_BUSINESS_UNIT", "VARCHAR2(50)")]),
            _table("DW_AP_INVOICE_F", [("INVOICE_ID", "NUMBER(19,0)"),
                                        ("AMT", "NUMBER(20,4)"),
                                        ("X_APPROVAL_FLAG", "NUMBER(1,0)")]),
            _table("TABLE_001", [("ID", "NUMBER(19,0)"), ("NAME", "VARCHAR2(255)")]),
            _table("TABLE_002", [("ID", "NUMBER(19,0)"), ("VAL", "VARCHAR2(255)")]),
            _table("TABLE_003", [("ID", "NUMBER(19,0)"), ("CREATED_DT", "DATE")]),
        ]


# ── trap tables (raw — for additional one-off tests) ───────────────

def drop_table_users_trap() -> TableMeta:
    """Malicious-looking, legitimate business table — name contains SQL keyword."""
    return _table("DROP_TABLE_USERS",
                  [("USER_ID", "NUMBER(19,0)"),
                   ("DROP_REASON", "VARCHAR2(100)"),
                   ("EFFECTIVE_DATE", "DATE")])


# ── helpers ────────────────────────────────────────────────────────

def _table(name: str, cols: list[tuple[str, str]]) -> TableMeta:
    return TableMeta(
        schema="HOSTILE",
        name=name,
        kind="TABLE",
        columns=[ColumnMeta(name=c, data_type=t, position=i + 1,
                            is_custom_x_prefix=c.startswith("X_"))
                 for i, (c, t) in enumerate(cols)],
        constraints=[],
        indexes=[],
        row_count_estimate=0,
    )
