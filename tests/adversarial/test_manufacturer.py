"""Adversarial #1 — manufacturer client with NO healthcare tables.

Verify the bootstrap + corpus learner produce a usable TenantProfile even
when zero healthcare-flavored tables (HCDS_*, PRACTICE_*, EPBCS_*) exist.
"""
import sys, tempfile, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest
from lab.bootstrap.bootstrap_client import bootstrap_client, verify_provenance_marker


MFG_TABLES = [
    "DW_GL_BALANCE_F",        # only seeded baseline
    "BOM_HEADER_D",
    "BOM_COMPONENT_D",
    "ROUTING_OPERATION_D",
    "PLANT_PRODUCTION_F",
    "MACHINE_DOWNTIME_F",
    "QUALITY_INSPECTION_F",
]


def test_bootstrap_succeeds_with_zero_healthcare():
    """A manufacturer corpus with no HCDS_*/PRACTICE_*/EPBCS_* must bootstrap cleanly."""
    td = Path(tempfile.mkdtemp())
    tp = bootstrap_client(
        tenant_name="mfg-test",
        connection_string="MFG_USER/dummy@//mfgcorp.example.com:1521/FREEPDB1",
        wallet_path="/dev/null",
        output_dir=td,
        discovered_tables=MFG_TABLES,
    )
    assert tp.tenant_name == "mfg-test"
    assert tp.schema_owner == "MFG_USER"
    assert "BOM_" in str(tp.expected_prefix_inventory)
    assert "HCDS_" not in str(tp.expected_prefix_inventory)
    assert "PRACTICE_" not in str(tp.expected_prefix_inventory)


def test_provenance_marker_created():
    td = Path(tempfile.mkdtemp())
    bootstrap_client(
        tenant_name="mfg-marker-test",
        connection_string="MFG_USER/x@//host:1521/SVC",
        wallet_path="/dev/null",
        output_dir=td,
        discovered_tables=MFG_TABLES,
    )
    assert verify_provenance_marker(td / "mfg-marker-test")


def test_idempotent_rerun():
    """Re-running bootstrap on the same tenant returns the existing profile."""
    td = Path(tempfile.mkdtemp())
    tp1 = bootstrap_client(
        tenant_name="mfg-idem",
        connection_string="MFG_USER/x@//host:1521/SVC",
        wallet_path="/dev/null",
        output_dir=td,
        discovered_tables=MFG_TABLES,
    )
    tp2 = bootstrap_client(
        tenant_name="mfg-idem",
        connection_string="MFG_USER/x@//host:1521/SVC",
        wallet_path="/dev/null",
        output_dir=td,
        discovered_tables=MFG_TABLES,
    )
    assert tp1.bootstrap_sha256 == tp2.bootstrap_sha256


def test_refuses_identity_drift():
    """Re-running with the SAME tenant_name but DIFFERENT connection refuses."""
    td = Path(tempfile.mkdtemp())
    bootstrap_client(
        tenant_name="mfg-drift",
        connection_string="MFG_USER/x@//host-a:1521/SVC",
        wallet_path="/dev/null",
        output_dir=td,
        discovered_tables=MFG_TABLES,
    )
    with pytest.raises(RuntimeError, match="disagrees with requested identity"):
        bootstrap_client(
            tenant_name="mfg-drift",
            connection_string="MFG_USER/x@//host-b:1521/SVC",  # different host
            wallet_path="/dev/null",
            output_dir=td,
            discovered_tables=MFG_TABLES,
        )
