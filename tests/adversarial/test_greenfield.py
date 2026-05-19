"""Adversarial #2 — greenfield Fusion tenant with NO W_* OBIA legacy.

A modern FDI deployment may have zero legacy. Verify bootstrap doesn't
falsely require legacy tables.
"""
import sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from lab.bootstrap.bootstrap_client import bootstrap_client


GREENFIELD_TABLES = [
    "DW_GL_BALANCE_F",
    "DW_AP_INVOICE_F",
    "FDI_SUBJECT_AREAS",
    "X_COST_CENTER_HIERARCHY",
    "X_PRACTICE_OVERLAY",
]


def test_no_obia_required():
    """Bootstrap must succeed on a corpus that has zero W_*/WC_* tables."""
    td = Path(tempfile.mkdtemp())
    tp = bootstrap_client(
        tenant_name="greenfield-test",
        connection_string="OAX_USER/x@//newclient.example.com:1521/PDB",
        wallet_path="/dev/null",
        output_dir=td,
        discovered_tables=GREENFIELD_TABLES,
    )
    # Should NOT have any W_* prefixes
    for prefix in tp.expected_prefix_inventory:
        assert not prefix.startswith("W_"), f"unexpected legacy prefix {prefix}"


def test_greenfield_has_x_prefix_recognized():
    """X_ tables (Alithya convention) should appear in expected_prefix_inventory."""
    td = Path(tempfile.mkdtemp())
    tp = bootstrap_client(
        tenant_name="greenfield-x",
        connection_string="OAX_USER/x@//host:1521/SVC",
        wallet_path="/dev/null",
        output_dir=td,
        discovered_tables=GREENFIELD_TABLES,
    )
    assert "X_" in tp.expected_prefix_inventory
