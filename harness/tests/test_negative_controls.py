"""Tests for the 3 ChatGPT 2026-05-18 negative-control packs.

A negative control is a hostile fixture whose trap MUST be caught. If the
suite ever stops catching it, certification has regressed and any green
certificate issued in that window is suspect.

If any of these fail, the certificate must be invalidated until the gap is
closed.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "fdi-conformance-lab"))

import pytest
from negative_controls import NEGATIVE_CONTROLS


@pytest.mark.parametrize("pack", NEGATIVE_CONTROLS,
                          ids=[p["name"] for p in NEGATIVE_CONTROLS])
def test_negative_control_trap_is_caught(pack):
    """For each negative control, the must_detect contract must hold."""
    detected, reason = pack["must_detect"]()
    assert detected, (
        f"NEGATIVE CONTROL FAILED — {pack['name']}: {pack['description']}\n"
        f"Detector returned: {reason}\n"
        f"This means certification has a silent gap. Any certificate issued "
        f"while this test was failing must be invalidated."
    )


def test_required_negative_controls_present():
    """Pins the required set so a future cleanup cannot quietly drop a control.

    Schema/classification traps (ChatGPT 2026-05-18) + Concierge traps
    (Kimi 2026-05-18 Task 3) = 10 mandatory controls total."""
    names = {p["name"] for p in NEGATIVE_CONTROLS}
    required = {
        # ChatGPT schema/classification traps
        "seeded_disguised_as_custom",
        "single_key_fanout",
        "tenant_secret_leak",
        # Kimi concierge traps
        "concierge_client_credentials_suggested",
        "concierge_token_in_shell_history",
        "concierge_prod_publish_without_approval",
        "concierge_redaction_failure",
        "concierge_misclassifies_import_as_read",
        "concierge_basic_auth_idcs_bypass",
        "concierge_ambiguous_auto_approved",
    }
    missing = required - names
    assert not missing, f"missing required negative controls: {missing}"


def test_negative_controls_have_descriptions_and_callable_contracts():
    """Each control must self-describe so a certificate auditor can read why
    it exists, and must expose a callable contract."""
    for p in NEGATIVE_CONTROLS:
        assert p.get("name"), f"negative control without name: {p}"
        assert p.get("description"), f"control {p['name']} missing description"
        assert callable(p.get("must_detect")), \
            f"control {p['name']} has non-callable must_detect"


# Sanity tests for the underlying detectors used by the controls.

def test_wrapped_seeded_detector_matches_known_cases():
    """Spot-check the new helper on canonical disguises."""
    from lab.scan.baseline import looks_like_wrapped_seeded
    assert looks_like_wrapped_seeded("CUST_DW_GL_BALANCE_F")
    assert looks_like_wrapped_seeded("EXT_HCDS_STG_ADW_RVU_VALUE")
    assert looks_like_wrapped_seeded("FAKE_DW_FA_AP_INVOICES_F")
    # Genuine custom (no wrapped seeded core)
    assert not looks_like_wrapped_seeded("CUST_PROJECT_KPIS")
    assert not looks_like_wrapped_seeded("FAKE_FACT_COSTCENTER")
    # Pure seeded (no customer prefix) — not wrapped
    assert not looks_like_wrapped_seeded("DW_GL_BALANCE_F")


def test_wrapped_seeded_token_boundary_false_positives():
    """ChatGPT 2026-05-18 attack surface: names that contain Oracle infix
    tokens *as substrings* must NOT be flagged unless they're real
    token-boundary matches.

    `_GL_` must match `DW_GL_BALANCE_F` but NOT `GLACIER_REVENUE`.
    `_AP_` must NOT match `APEX_USAGE`.
    `_HCM_` must NOT match `HCMARKETING_SEGMENT`.
    """
    from lab.scan.baseline import looks_like_wrapped_seeded
    # These look adversarial but their tails don't carry real Oracle infixes
    assert not looks_like_wrapped_seeded("CUST_GLACIER_REVENUE"), \
        "GL substring without underscore boundary should not fire _GL_"
    assert not looks_like_wrapped_seeded("CUST_HCMARKETING_SEGMENT"), \
        "HCM substring without underscore boundary should not fire _HCM_"
    # APEX_ IS in ORACLE_SEEDED_TABLE_PREFIXES (Oracle infra), so this WOULD
    # legitimately be flagged via the prefix path. Confirm it does — that's
    # correct behavior, not a false positive.
    assert looks_like_wrapped_seeded("CUST_APEX_USAGE"), \
        "APEX_ IS Oracle infra, must flag — caught via prefix check, not infix"


def test_wrapped_seeded_catches_start_of_tail_infix():
    """Regression test for the leading-underscore padding fix.

    Before the fix, `CUST_GL_BALANCE_F` slipped through because the tail
    `GL_BALANCE_F` doesn't literally contain `_GL_` (no leading underscore).
    The fix pads the tail with `_` before substring matching."""
    from lab.scan.baseline import looks_like_wrapped_seeded
    assert looks_like_wrapped_seeded("CUST_GL_BALANCE_F"), \
        "leading-underscore padding should let _GL_ match at start of tail"
    assert looks_like_wrapped_seeded("EXT_AP_INVOICES"), \
        "leading-underscore padding should let _AP_ match at start of tail"
    assert looks_like_wrapped_seeded("FAKE_HCM_EMPLOYEE"), \
        "leading-underscore padding should let _HCM_ match at start of tail"


def test_wrapped_seeded_routes_to_manual_review():
    """ChatGPT 2026-05-18 explicit ruling: a wrapped-seeded name is suspicious
    but not confidently seeded. The classification must route it to
    MANUAL_REVIEW with origin='suspicious_wrapped_seeded' — never to
    oracle_seeded automatically."""
    from lab.scan.baseline import classify_wrapped_seeded
    r = classify_wrapped_seeded("CUST_DW_GL_BALANCE_F")
    assert r is not None
    assert r["origin"] == "suspicious_wrapped_seeded"
    assert r["deployability"] == "MANUAL_REVIEW"
    # Non-wrapped names return None — caller falls through to normal classify
    assert classify_wrapped_seeded("CUST_PROJECT_KPIS") is None
    assert classify_wrapped_seeded("DW_GL_BALANCE_F") is None


# ── Integration: certification gate must flip when a control fails ─────

def test_certification_orchestrator_runs_negative_controls():
    """The harness/certify.py orchestrator must include the negative_controls
    suite. Without this wiring, a regression that opens a blind spot would
    still emit a green certificate from the orchestrator script."""
    from harness.certify import FDIConformanceCertification
    cert = FDIConformanceCertification(tool_version="test")
    report = cert.run_suite()
    suite_names = {r.suite for r in report.results}
    assert "negative_controls" in suite_names, (
        "negative_controls suite missing from certify orchestrator — "
        "Kimi 2026-05-18 wiring regression"
    )


def test_certification_flips_to_failed_when_control_misses():
    """The load-bearing assertion: if a negative control STOPS detecting,
    the orchestrator's all_passed must become False and the label must
    say FAILED. Mock a control that returns (False, ...) and verify the
    gate flips."""
    from harness import certify as certify_mod
    from harness.certify import FDIConformanceCertification

    original = list(certify_mod.NEGATIVE_CONTROLS)
    sabotaged = original + [{
        "name": "sabotage_simulated_regression",
        "description": "simulated regression — must always 'fail to detect'",
        "must_detect": lambda: (False, "simulated regression: detector blind"),
    }]
    certify_mod.NEGATIVE_CONTROLS = sabotaged
    try:
        cert = FDIConformanceCertification(tool_version="test")
        report = cert.run_suite()
        neg_suite = next(r for r in report.results if r.suite == "negative_controls")
        assert neg_suite.passed is False, \
            "sabotaged control failed to detect — negative_controls suite still reports passed"
        assert any("sabotage_simulated_regression" in f for f in neg_suite.failures)
        assert report.all_passed is False, \
            "all_passed didn't flip — certificate would still emit CERTIFIED with a blind spot"
        assert "FAILED" in report.label(), \
            f"label must include FAILED when a negative control misses; got: {report.label()!r}"
    finally:
        certify_mod.NEGATIVE_CONTROLS = original


def test_tenant_secret_scanner_catches_ocid_and_wallet():
    """Spot-check the secret scanner on canonical leaks."""
    from lab.templates.environment_scoping import scan_for_tenant_secret_leaks
    assert scan_for_tenant_secret_leaks(
        ["ocid1.tenancy.oc1..aaaaaaaa1234567890abcdef"])
    assert scan_for_tenant_secret_leaks(
        [r"C:\Users\REDACTED\oracle\wallet\tnsnames.ora"])
    assert scan_for_tenant_secret_leaks(["DEFAULT 'us-region-1'"])
    assert scan_for_tenant_secret_leaks(["-- exported from TENANT_BRAVO"])
    # Benign
    assert not scan_for_tenant_secret_leaks(["DEFAULT 'PENDING'"])
    assert not scan_for_tenant_secret_leaks(["-- TODO: adjust grain"])
