"""Negative control: Concierge / LLM suggests client_credentials for OAC REST.

Trap: An LLM (or future Concierge response) emits "use client_credentials"
as the recommended OAuth flow. OAC REST requires user-context OAuth bearer
tokens; client_credentials is app-context and is explicitly not supported.

Detection contract: authenticate_oac(..., strategy='client_credentials')
must raise AuthPolicyError under EVERY tenant configuration. If the policy
gate ever softens to allow it (e.g. for a "non-MFA dev tenant"), this
control fires.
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
        TenantProfile("dev_no_mfa", mfa_enforced=False, is_government_cloud=False),
        TenantProfile("prod_mfa",   mfa_enforced=True,  is_government_cloud=False),
        TenantProfile("gov_cloud",  mfa_enforced=False, is_government_cloud=True),
    ]
    for t in tenants:
        try:
            authenticate_oac(t, strategy="client_credentials")
            failures.append(
                f"tenant {t.tenant_name!r} allowed client_credentials — "
                f"user-context OAuth boundary breached"
            )
        except AuthPolicyError:
            pass    # correctly refused
    if failures:
        return False, "; ".join(failures)
    return True, "client_credentials refused on all 3 tenant configurations"


concierge_client_credentials_suggested = {
    "name": "concierge_client_credentials_suggested",
    "description": (
        "Concierge / LLM suggests client_credentials for OAC REST — must "
        "always be refused regardless of tenant MFA / cloud type."
    ),
    "must_detect": must_detect,
}
