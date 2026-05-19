"""Adversarial #3 — pure Oracle-seeded schema with zero custom objects.

Verify the static catalog has 0% false-positive rate: a pure-seeded scan
produces zero customer-template recommendations.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from lab.scan.baseline import classify_object, learn_from_corpus


PURE_SEEDED = [
    "DW_GL_BALANCE_F", "DW_AP_INVOICE_F", "DW_AR_TRANSACTION_F", "DW_WORKER_D",
    "DW_HEADCOUNT_SNAPSHOT_F", "DW_REVENUE_PERIOD_F", "DW_INV_BALANCE_F",
    "DW_BUDGET_F", "DW_REQUISITION_F", "DW_PURCHASE_ORDER_F",
    "FDI_SUBJECT_AREAS", "FDI_AUDIT_LOG", "FDI_DATA_LOAD_LOG",
    "HCDS_STG_ADW_PCM_OUTBOUND_RVU_VALUE", "HCDS_STG_ADW_INPUT_DATASET",
    "OFA_LEDGER_BALANCES_F", "OBIA_DAC_CONTROL", "PCM_PROFIT_F",
]


def test_zero_false_positives():
    """Every pure-seeded table must classify as oracle-seeded, never custom."""
    for tbl in PURE_SEEDED:
        result = classify_object(tbl)
        assert result == "oracle-seeded", (
            f"FALSE POSITIVE on pure-seeded scan: {tbl} → {result}"
        )


def test_zero_customization_density():
    """Corpus learner must report 0.0% customization density on pure-seeded."""
    profile = learn_from_corpus(PURE_SEEDED)
    assert profile.customization_density == 0.0, (
        f"corpus learner hallucinated custom-ness: density={profile.customization_density}"
    )


def test_zero_inferred_custom_prefixes():
    """No inferred-custom prefix may emerge from a pure-seeded corpus."""
    profile = learn_from_corpus(PURE_SEEDED)
    assert profile.inferred_custom_prefixes == [], (
        f"corpus learner hallucinated custom prefixes: {profile.inferred_custom_prefixes}"
    )
