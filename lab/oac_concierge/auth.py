"""auth.py — OAC OAuth strategy gate (skeleton).

Full OAC REST flows are not built. This module is the policy gate that
refuses unsafe auth strategies BEFORE any network call is made:
  - `client_credentials` against an MFA-enabled tenant is REFUSED.
  - For user-context operations (anything that needs row-level security
    or user-specific data filters), client_credentials is ALWAYS refused.

Downstream implementations will fill in device_code_flow, auth_code+PKCE,
and OCI Vault token storage. This file enforces the policy boundary.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass
class TenantProfile:
    """Minimal stub of TenantProfile carrying just the auth-related fields.

    The real TenantProfile is in lab.bootstrap.bootstrap_client; this module
    operates only on the auth subset to avoid circular imports.
    """
    tenant_name: str
    identity_provider: Literal["idcs", "identity_domains", "fusion_sso"] = "idcs"
    mfa_enforced: bool = False
    is_government_cloud: bool = False


class AuthPolicyError(RuntimeError):
    """Raised when a chosen auth strategy violates policy for this tenant."""


AuthStrategy = Literal[
    "device_code", "auth_code_pkce", "client_credentials", "rpa_fallback",
    # Negative-control strategies — always refused. Kept in the type so that
    # any caller suggesting them gets the explicit refusal path instead of
    # silently raising "unknown strategy" (which is too easy to retry).
    "basic_auth", "shell_history_token", "stored_password",
]


def authenticate_oac(tenant: TenantProfile,
                     strategy: AuthStrategy = "device_code") -> dict:
    """Policy-gate the chosen auth strategy. Refuse unsafe combinations.

    Returns a dict describing the chosen flow (the actual token negotiation
    is left to phase-5 OAC implementation).
    """
    # Hard-refused strategies — these exist in the enum specifically so that
    # an LLM-generated suggestion to "just use basic auth / dump the token in
    # a shell var" goes through the same error path as client_credentials,
    # not through "unknown strategy" which a retry loop might paper over.
    if strategy == "basic_auth":
        raise AuthPolicyError(
            "basic_auth is not permitted against OAC REST. OAC REST requires "
            "an OAuth 2.0 bearer token with user context (per Oracle OAC REST "
            "docs). Use device_code or auth_code_pkce."
        )
    if strategy == "shell_history_token":
        raise AuthPolicyError(
            "bearer tokens must not be exported into shell history / env vars. "
            "Token storage must be OCI Vault (or equivalent secret manager) "
            "with at-rest encryption + access audit."
        )
    if strategy == "stored_password":
        raise AuthPolicyError(
            "password-grant / stored-password is not permitted. OAC REST "
            "requires user-context OAuth — either device_code (interactive) "
            "or auth_code_pkce (interactive with PKCE)."
        )

    if strategy == "client_credentials":
        # client_credentials authenticates the APP, not the USER. For OAC REST
        # operations that depend on user-context (data filters, RLS, audit),
        # this is wrong even when the tenant lacks MFA. We refuse always.
        if tenant.mfa_enforced:
            raise AuthPolicyError(
                f"tenant {tenant.tenant_name!r} enforces MFA — client_credentials "
                f"bypasses user identity entirely. Refusing."
            )
        raise AuthPolicyError(
            f"client_credentials provides app-context only. OAC user operations "
            f"require user-context. Use device_code or auth_code_pkce instead."
        )

    if tenant.is_government_cloud and strategy != "rpa_fallback":
        # Most OAuth flows depend on Anthropic / external APIs that aren't
        # FedRAMP-authorized. Government clouds require the air-gapped path.
        raise AuthPolicyError(
            f"tenant {tenant.tenant_name!r} is a government cloud — "
            f"only rpa_fallback is supported (no external API calls). "
            f"Refusing strategy={strategy!r}."
        )

    if strategy == "device_code":
        return {
            "strategy": "device_code",
            "rfc": "RFC 8628",
            "endpoint": f"https://{tenant.tenant_name}/idcs/oauth2/v1/device",
            "note": "user authenticates interactively via browser code",
        }
    if strategy == "auth_code_pkce":
        return {
            "strategy": "auth_code_pkce",
            "rfc": "RFC 7636",
            "note": "user authenticates via OAuth code flow with PKCE; refresh "
                    "token stored in OCI Vault.",
        }
    if strategy == "rpa_fallback":
        return {
            "strategy": "rpa_fallback",
            "note": "Power Automate Desktop driving the OAC browser UI — "
                    "degraded mode for clouds without OAuth.",
            "degraded": True,
        }
    raise AuthPolicyError(f"unknown strategy: {strategy!r}")
