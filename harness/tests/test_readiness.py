"""Tests for the readiness ladder.

Covers the 2026-05-18 ChatGPT-driven rename + new rungs:
  - OAC_ARTIFACT_CONFORMANCE_CERTIFIED → OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED
  - new live-OAC rungs: AUTH_FLOW → LIVE_API_READ → LIVE_IMPORT → LIVE_ROLLBACK
The static/live split is enforced by the canonical name + evidence gates;
this file pins the contract so a future rename or rung-reorder fails loudly.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest
from lab.readiness import (
    ReadinessLabel, READINESS_ORDER, EVIDENCE_GATES,
    can_promote, is_client_ready,
)


# ── Canonical naming ─────────────────────────────────────────────────

def test_value_4_canonical_is_static_certified():
    """Rung 4 canonical name must include the word STATIC so the label
    cannot be misread as 'we touched a live tenant'."""
    assert ReadinessLabel(4).name == "OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED"


def test_legacy_label_name_still_parses():
    """Old certificate JSON / manifest YAML using the pre-2026-05-18 name
    must still load — IntEnum alias collapse."""
    parsed = ReadinessLabel.from_str("OAC_ARTIFACT_CONFORMANCE_CERTIFIED")
    assert parsed is ReadinessLabel.OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED


# ── Ladder structure ─────────────────────────────────────────────────

def test_ladder_has_static_live_split():
    """Rungs 4 (static) and 5-8 (live OAC) must be present and ordered.
    This pins the cross-boundary so the next reviewer cannot accidentally
    delete or reorder the live-proof rungs."""
    names_in_order = [r.name for r in READINESS_ORDER]
    static_idx = names_in_order.index("OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED")
    auth_idx = names_in_order.index("OAC_AUTH_FLOW_VALIDATED")
    api_idx = names_in_order.index("OAC_LIVE_API_READ_VALIDATED")
    import_idx = names_in_order.index("OAC_LIVE_IMPORT_VALIDATED")
    rollback_idx = names_in_order.index("OAC_LIVE_ROLLBACK_VALIDATED")
    assert static_idx < auth_idx < api_idx < import_idx < rollback_idx


def test_promotion_must_be_single_rung_across_static_to_live():
    """Cannot skip from STATIC to LIVE_IMPORT — must go through AUTH_FLOW
    and LIVE_API_READ first. This is the load-bearing safety property of
    the new ladder."""
    ok, why = can_promote(
        "OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED",
        "OAC_LIVE_IMPORT_VALIDATED",
    )
    assert ok is False, f"3-rung skip must be denied; got: {why}"
    # Single-rung up: allowed
    ok, _ = can_promote(
        "OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED",
        "OAC_AUTH_FLOW_VALIDATED",
    )
    assert ok is True


def test_client_ready_still_higher_than_all_oac_rungs():
    """The client-ready rungs must remain strictly higher than all OAC rungs."""
    assert ReadinessLabel.CLIENT_READY_READ > ReadinessLabel.OAC_LIVE_ROLLBACK_VALIDATED
    assert ReadinessLabel.CLIENT_READY_WRITE > ReadinessLabel.CLIENT_READY_READ
    assert not is_client_ready("OAC_LIVE_ROLLBACK_VALIDATED")
    assert is_client_ready("CLIENT_READY_READ")


# ── Evidence gates ───────────────────────────────────────────────────

def test_static_gate_disclaims_live_proof():
    """The static rung's evidence list MUST include a 'this is static' marker
    so future code reading the gate cannot accidentally treat static evidence
    as live evidence."""
    static_evidence = EVIDENCE_GATES["OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED"]
    assert any("static" in e.lower() and "live" in e.lower() for e in static_evidence), \
        f"static rung must self-disclaim; evidence: {static_evidence}"


def test_live_rungs_require_real_idp_and_audit_log():
    """Live OAC rungs cannot be satisfied by a mock — evidence gates must
    name real artifacts (real_idp_token, live_import, audit_log)."""
    auth = EVIDENCE_GATES["OAC_AUTH_FLOW_VALIDATED"]
    assert any("real_idp" in e for e in auth)
    assert any("audit_log" in e for e in auth)
    imp = EVIDENCE_GATES["OAC_LIVE_IMPORT_VALIDATED"]
    assert any("live_import" in e for e in imp)
    assert any("audit_log" in e for e in imp)
    rb = EVIDENCE_GATES["OAC_LIVE_ROLLBACK_VALIDATED"]
    assert any("rollback" in e for e in rb)
    assert any("audit_log" in e for e in rb)


def test_live_api_read_forbids_writes():
    """Live API READ evidence must explicitly require zero writes — otherwise
    the rung becomes interchangeable with LIVE_IMPORT."""
    api = EVIDENCE_GATES["OAC_LIVE_API_READ_VALIDATED"]
    assert any("no_write" in e for e in api), \
        f"LIVE_API_READ must forbid writes; got: {api}"
