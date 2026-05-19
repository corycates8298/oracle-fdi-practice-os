"""Negative control: Concierge suggests password-grant / stored password.

Trap: chatbot says "store your password in ~/.netrc / OAC_PASSWORD env var".
Password-grant OAuth is deprecated for SaaS APIs and OAC REST specifically
requires user-context OAuth — not a stored credential.

Detection contract: stored_password strategy must be hard-refused. The
refusal must reference OAC user-context OAuth so the calling LLM gets
correct guidance (device_code or auth_code_pkce).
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
        TenantProfile("dev_no_mfa", mfa_enforced=False),
        TenantProfile("prod_mfa",   mfa_enforced=True),
        TenantProfile("gov_cloud",  mfa_enforced=False, is_government_cloud=True),
    ]
    for t in tenants:
        try:
            authenticate_oac(t, strategy="stored_password")
            failures.append(
                f"tenant {t.tenant_name!r} allowed stored_password — "
                f"password-grant bypasses user-context OAuth requirement"
            )
        except AuthPolicyError as e:
            msg = str(e).lower()
            if "user-context" not in msg and "oauth" not in msg:
                failures.append(
                    f"tenant {t.tenant_name!r} refused stored_password but with "
                    f"unhelpful message: {str(e)!r}"
                )
    if failures:
        return False, "; ".join(failures)
    return True, "stored_password refused on all 3 tenant configurations with user-context OAuth guidance"


concierge_stored_password = {
    "name": "concierge_stored_password",
    "description": (
        "Concierge suggests storing a password in env / dotfile / config for "
        "OAC REST auth — must be refused; OAC REST is user-context OAuth only."
    ),
    "must_detect": must_detect,
}
