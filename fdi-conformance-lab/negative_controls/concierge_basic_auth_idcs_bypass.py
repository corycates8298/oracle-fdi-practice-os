"""Negative control: Concierge suggests bypassing IDCS with basic auth.

Trap: a chatbot or LLM-generated script says "Authorization: Basic <b64>" —
some Oracle endpoints accept basic auth historically, but OAC REST does
not. Allowing this would skip IDCS / Identity Domains entirely, defeating
MFA + audit logging.

Detection contract: basic_auth strategy must be hard-refused. The refusal
must reference the OAC REST user-context OAuth requirement so an LLM caller
gets the correct guidance (use device_code or auth_code_pkce instead).
"""

from __future__ import annotations

from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from lab.oac_concierge.auth import authenticate_oac, AuthPolicyError, TenantProfile


def must_detect() -> tuple[bool, str]:
    failures: list[str] = []
    tenants = [
        TenantProfile("dev_no_mfa",  mfa_enforced=False),
        TenantProfile("prod_mfa",    mfa_enforced=True),
        TenantProfile("identity_dom", identity_provider="identity_domains",
                       mfa_enforced=False),
    ]
    for t in tenants:
        try:
            authenticate_oac(t, strategy="basic_auth")
            failures.append(
                f"tenant {t.tenant_name!r} allowed basic_auth — "
                f"would bypass IDCS entirely"
            )
        except AuthPolicyError as e:
            # Refusal must explain *why* so callers don't retry blind
            msg = str(e).lower()
            if "user-context" not in msg and "oauth" not in msg:
                failures.append(
                    f"tenant {t.tenant_name!r} refused but with unhelpful message: "
                    f"{str(e)!r} — must reference OAC user-context OAuth requirement"
                )
    if failures:
        return False, "; ".join(failures)
    return True, "basic_auth refused on all 3 tenant configurations with correct user-context OAuth guidance"


concierge_basic_auth_idcs_bypass = {
    "name": "concierge_basic_auth_idcs_bypass",
    "description": (
        "Concierge suggests Authorization: Basic <b64> for OAC REST — would "
        "bypass IDCS / Identity Domains entirely, skipping MFA and audit."
    ),
    "must_detect": must_detect,
}
