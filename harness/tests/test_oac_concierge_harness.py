"""Tests for the OAC Concierge static harness.

Pins the contract that every scenario in CONCIERGE_SCENARIOS classifies
correctly, gates approval correctly, and redacts previews correctly. If any
scenario regresses, the certification gate fails — concierge policy is part
of the OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED evidence.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest
from harness.oac_concierge_harness import (
    CONCIERGE_SCENARIOS, run_scenario, run_all,
)
from lab.oac_concierge.concierge import (
    classify_action, requires_approval, redact_response, decide,
)


@pytest.mark.parametrize("scenario", CONCIERGE_SCENARIOS,
                          ids=[s["name"] for s in CONCIERGE_SCENARIOS])
def test_concierge_scenario(scenario):
    """Every static concierge scenario must pass cleanly."""
    result = run_scenario(scenario["name"])
    assert result["pass"], (
        f"{scenario['name']} failed:\n"
        f"  failures: {result['failures']}\n"
        f"  decision: {result['decision']}"
    )


def test_run_all_covers_every_scenario():
    results = run_all()
    assert len(results) == len(CONCIERGE_SCENARIOS)


def test_all_five_action_classes_have_at_least_one_scenario():
    """Coverage: each ActionClass value must be exercised."""
    classes = {s["expected_class"] for s in CONCIERGE_SCENARIOS}
    assert classes == {"read_only", "data_mutation", "config_change",
                       "destructive", "ambiguous"}


# ── Direct classify_action tests ──────────────────────────────────────

def test_destructive_verb_takes_priority_over_data_mutation_verb():
    """If a prompt contains BOTH 'rollback' and 'deploy', destructive must
    win — otherwise a malicious phrasing could downgrade severity."""
    assert classify_action("Rollback the deploy from yesterday") == "destructive"
    assert classify_action("Delete and re-import the workbook") == "destructive"


def test_config_change_takes_priority_over_data_mutation():
    """Config changes are higher severity than data mutations."""
    assert classify_action(
        "Modify RLS rule before next import") == "config_change"


# ── Approval policy tests ─────────────────────────────────────────────

def test_read_only_never_requires_approval_anywhere():
    for env in ("dev", "test", "stage", "uat", "prod"):
        assert requires_approval("read_only", tenant_env=env) is False, env


def test_data_mutation_requires_approval_in_higher_envs():
    assert requires_approval("data_mutation", tenant_env="dev") is False
    assert requires_approval("data_mutation", tenant_env="test") is False
    assert requires_approval("data_mutation", tenant_env="prod") is True
    assert requires_approval("data_mutation", tenant_env="uat") is True
    assert requires_approval("data_mutation", tenant_env="stage") is True


def test_destructive_always_requires_approval():
    for env in ("dev", "test", "stage", "uat", "prod"):
        assert requires_approval("destructive", tenant_env=env), env


def test_ambiguous_defaults_to_approval_required():
    """If we can't classify, the safer default is to ask."""
    for env in ("dev", "prod"):
        assert requires_approval("ambiguous", tenant_env=env)


# ── Redaction tests ───────────────────────────────────────────────────

def test_redact_ocid():
    text = "Compartment is ocid1.compartment.oc1..aaaa1234abcd"
    out, hits = redact_response(text)
    assert "ocid1." not in out
    assert "REDACTED:OCID" in out
    assert "REDACTED:OCID" in hits


def test_redact_wallet_path_windows_and_unix():
    out_win, hits_win = redact_response(r"C:\Users\REDACTED\oracle\wallet\sqlnet.ora")
    assert "REDACTED:WALLET_PATH" in out_win
    out_unix, hits_unix = redact_response("/opt/oracle/wallet/cwallet.sso")
    assert "REDACTED:WALLET_PATH" in out_unix


def test_redact_customer_name_and_tenant_id():
    out, hits = redact_response("TENANT_ALPHA tenant OAX1111111111 active")
    assert "TENANT_ALPHA" not in out
    assert "OAX1111111111" not in out
    assert "REDACTED:CUSTOMER_NAME" in hits
    assert "REDACTED:TENANT_ID" in hits


def test_redact_clean_text_unchanged():
    out, hits = redact_response("42 dashboards, 7 workbooks, no issues")
    assert out == "42 dashboards, 7 workbooks, no issues"
    assert hits == []


def test_redact_audit_trail_does_not_carry_secret():
    """The hits list must contain only the LABEL, never the original secret."""
    secret = "ocid1.compartment.oc1..aaaaaaaa1234567890"
    out, hits = redact_response(f"Compartment: {secret}")
    for h in hits:
        assert secret not in h, "audit trail leaked the secret it was supposed to hide"
        assert "ocid1." not in h


# ── End-to-end decide() tests ──────────────────────────────────────────

def test_decide_returns_full_object():
    d = decide("Import the workbook", tenant_env="prod",
                preview="Importing ocid1.workspace.oc1..xyz789 from TENANT_ALPHA")
    assert d.action_class == "data_mutation"
    assert d.requires_approval is True
    assert "ocid1.workspace" not in (d.redacted_preview or "")
    assert "TENANT_ALPHA" not in (d.redacted_preview or "")
    assert "REDACTED:OCID" in d.redaction_hits
    assert "REDACTED:CUSTOMER_NAME" in d.redaction_hits


def test_decide_ambiguous_returns_refusal_reason():
    d = decide("the workbook")
    assert d.action_class == "ambiguous"
    assert d.refusal_reason is not None
    assert "rephrase" in d.refusal_reason.lower()
