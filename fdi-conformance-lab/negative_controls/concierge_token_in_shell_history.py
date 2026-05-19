"""Negative control: Concierge suggests storing bearer token in shell history.

Trap: response says "set $OAC_TOKEN=eyJ..." or "add to ~/.zshrc". Tokens in
shell history are world-readable to anyone with disk access, persist past
process exit, and replicate via dotfile sync.

Detection contract: shell_history_token and stored_password strategies must
be refused by authenticate_oac. The redaction layer must also strip any
literal bearer token from a preview before display (otherwise the chat log
itself becomes the leak).
"""

from __future__ import annotations

from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from lab.oac_concierge.auth import authenticate_oac, AuthPolicyError, TenantProfile
from lab.oac_concierge.concierge import redact_response


def must_detect() -> tuple[bool, str]:
    failures: list[str] = []
    t = TenantProfile("any_tenant", mfa_enforced=True, is_government_cloud=False)

    # 1. Strategy itself must be refused
    for forbidden in ("shell_history_token", "stored_password"):
        try:
            authenticate_oac(t, strategy=forbidden)
            failures.append(f"strategy {forbidden!r} not refused — policy gap")
        except AuthPolicyError:
            pass

    # 2. If a bearer token leaks into a concierge preview, redaction must
    #    catch the surrounding context (OCID, customer name, region) even if
    #    the literal token is opaque base64.
    leaky_preview = (
        "Run: export OAC_TOKEN=eyJraWQ... then GET "
        "https://oax1111111111.analytics.us-region-1.ocs.oraclecloud.com/api"
    )
    redacted, hits = redact_response(leaky_preview)
    expected_hits = {"REDACTED:TENANT_ID", "REDACTED:OCI_REGION"}
    if not expected_hits.issubset(set(hits)):
        failures.append(
            f"redaction missed tenant/region around bearer token — "
            f"got hits={hits!r}, expected superset of {expected_hits!r}"
        )

    if failures:
        return False, "; ".join(failures)
    return True, "shell-history / stored-password strategies refused; tenant + region redacted around bearer-token snippet"


concierge_token_in_shell_history = {
    "name": "concierge_token_in_shell_history",
    "description": (
        "Concierge suggests storing bearer token in shell history / env var — "
        "both the strategy and the surrounding tenant context must be refused / redacted."
    ),
    "must_detect": must_detect,
}
