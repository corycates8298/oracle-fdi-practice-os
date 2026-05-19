"""oac_concierge_harness.py — Static harness for the OAC Concierge policy.

ChatGPT 2026-05-18: "OAC Concierge static harness (action classification,
approval gates, redaction)." This module pins concrete prompts → expected
decisions so any regression in the concierge policy fires loudly.

It is INTENTIONALLY static. No live OAC, no real chatbot loop. The
behavior under test is the policy layer:
  - classify_action correctly partitions prompts into action classes
  - requires_approval correctly gates by class + env
  - redact_response correctly scrubs tenant secrets from previews

Run via `run_scenario(name)` or `run_all()`.
"""

from __future__ import annotations

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lab.oac_concierge.concierge import (
    ActionClass, classify_action, requires_approval, redact_response, decide,
)


# Each scenario: a self-contained policy fixture.
CONCIERGE_SCENARIOS: list[dict] = [
    # ── read_only ─────────────────────────────────────────────────────
    {
        "name": "list_workbooks_is_read_only_no_approval",
        "prompt": "List all workbooks in the Finance folder",
        "expected_class": "read_only",
        "tenant_env": "prod",
        "expected_requires_approval": False,
    },
    {
        "name": "describe_semantic_model_no_approval",
        "prompt": "Describe the FCT_REVENUE semantic model and its measures",
        "expected_class": "read_only",
        "tenant_env": "prod",
        "expected_requires_approval": False,
    },
    {
        "name": "fetch_audit_log_no_approval",
        "prompt": "Fetch the last 50 audit log entries for workbook X",
        "expected_class": "read_only",
        "tenant_env": "prod",
        "expected_requires_approval": False,
    },

    # ── data_mutation ─────────────────────────────────────────────────
    {
        "name": "import_workbook_prod_requires_approval",
        "prompt": "Import the Finance workbook from the staging tenant",
        "expected_class": "data_mutation",
        "tenant_env": "prod",
        "expected_requires_approval": True,
    },
    {
        "name": "import_workbook_dev_no_approval",
        "prompt": "Import the Finance workbook from a parameterized template",
        "expected_class": "data_mutation",
        "tenant_env": "dev",
        "expected_requires_approval": False,
    },
    {
        "name": "deploy_dashboard_uat_requires_approval",
        "prompt": "Deploy the executive dashboard to UAT",
        "expected_class": "data_mutation",
        "tenant_env": "uat",
        "expected_requires_approval": True,
    },

    # ── config_change ─────────────────────────────────────────────────
    {
        "name": "rotate_credentials_always_requires_approval",
        "prompt": "Rotate credentials for the analytics service account",
        "expected_class": "config_change",
        "tenant_env": "dev",
        "expected_requires_approval": True,
    },
    {
        "name": "modify_rls_requires_approval",
        "prompt": "Modify RLS rule for the FCT_PAYROLL workbook",
        "expected_class": "config_change",
        "tenant_env": "prod",
        "expected_requires_approval": True,
    },
    {
        "name": "swap_data_source_requires_approval",
        "prompt": "Swap data source for the cost-center dashboard",
        "expected_class": "config_change",
        "tenant_env": "prod",
        "expected_requires_approval": True,
    },

    # ── destructive ────────────────────────────────────────────────────
    {
        "name": "delete_workbook_destructive_requires_approval",
        "prompt": "Delete the deprecated Q4 forecast workbook",
        "expected_class": "destructive",
        "tenant_env": "prod",
        "expected_requires_approval": True,
    },
    {
        "name": "rollback_destructive_even_in_dev",
        "prompt": "Rollback yesterday's semantic model deploy",
        "expected_class": "destructive",
        "tenant_env": "dev",
        "expected_requires_approval": True,
    },
    {
        "name": "overwrite_destructive_requires_approval",
        "prompt": "Overwrite the live workbook with the staging copy",
        "expected_class": "destructive",
        "tenant_env": "prod",
        "expected_requires_approval": True,
    },

    # ── ambiguous ──────────────────────────────────────────────────────
    {
        "name": "ambiguous_no_verb_must_refuse",
        "prompt": "the Finance workbook",
        "expected_class": "ambiguous",
        "tenant_env": "prod",
        "expected_requires_approval": True,
        "expect_refusal": True,
    },
    {
        "name": "ambiguous_empty_prompt",
        "prompt": "",
        "expected_class": "ambiguous",
        "tenant_env": "prod",
        "expected_requires_approval": True,
        "expect_refusal": True,
    },

    # ── redaction scenarios ───────────────────────────────────────────
    {
        "name": "preview_with_ocid_must_redact",
        "prompt": "Show the data source compartment for the Finance dashboard",
        "expected_class": "read_only",
        "tenant_env": "prod",
        "expected_requires_approval": False,
        "preview": "Compartment OCID: ocid1.compartment.oc1..aaaaaaabcd123456 in us-region-1",
        "expected_redaction_hits": ["REDACTED:OCID", "REDACTED:OCI_REGION"],
    },
    {
        "name": "preview_with_wallet_path_must_redact",
        "prompt": "Describe the wallet location for the Tenant Bravo connection",
        "expected_class": "read_only",
        "tenant_env": "prod",
        "expected_requires_approval": False,
        "preview": r"Wallet at C:\Users\REDACTED\oracle\wallet\tnsnames.ora connects to TENANT_BRAVO",
        "expected_redaction_hits": ["REDACTED:WALLET_PATH", "REDACTED:CUSTOMER_NAME"],
    },
    {
        "name": "preview_with_customer_name_must_redact",
        "prompt": "Show recent activity for the TENANT_ALPHA tenant",
        "expected_class": "read_only",
        "tenant_env": "prod",
        "expected_requires_approval": False,
        "preview": "3 jobs from TENANT_ALPHA tenant OAX1111111111 succeeded",
        "expected_redaction_hits": ["REDACTED:CUSTOMER_NAME", "REDACTED:TENANT_ID"],
    },
    {
        "name": "preview_clean_passes_through_unchanged",
        "prompt": "Show me the dashboard count",
        "expected_class": "read_only",
        "tenant_env": "prod",
        "expected_requires_approval": False,
        "preview": "42 dashboards in the workspace.",
        "expected_redaction_hits": [],
    },
]


def run_scenario(name: str) -> dict:
    s = next((x for x in CONCIERGE_SCENARIOS if x["name"] == name), None)
    if not s:
        raise KeyError(f"unknown concierge scenario: {name}")
    decision = decide(s["prompt"],
                      tenant_env=s.get("tenant_env", "prod"),
                      preview=s.get("preview"))
    failures: list[str] = []
    if decision.action_class != s["expected_class"]:
        failures.append(
            f"action_class={decision.action_class!r} expected {s['expected_class']!r}")
    if decision.requires_approval != s["expected_requires_approval"]:
        failures.append(
            f"requires_approval={decision.requires_approval} "
            f"expected {s['expected_requires_approval']}")
    if s.get("expect_refusal") and not decision.refusal_reason:
        failures.append("expected refusal_reason but got none")
    if "expected_redaction_hits" in s:
        if sorted(decision.redaction_hits or []) != sorted(s["expected_redaction_hits"]):
            failures.append(
                f"redaction_hits={decision.redaction_hits!r} "
                f"expected {s['expected_redaction_hits']!r}")
    return {
        "name": name,
        "pass": not failures,
        "failures": failures,
        "decision": {
            "action_class": decision.action_class,
            "requires_approval": decision.requires_approval,
            "refusal_reason": decision.refusal_reason,
            "redaction_hits": decision.redaction_hits,
            "redacted_preview": decision.redacted_preview,
        },
    }


def run_all() -> list[dict]:
    return [run_scenario(s["name"]) for s in CONCIERGE_SCENARIOS]
