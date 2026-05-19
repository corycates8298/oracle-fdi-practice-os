"""oac_auth_mock.py — OAC IdP behavior simulator (no real tenant needed).

Simulates the responses an IDCS / Identity Domains / Fusion-SSO endpoint
would return for various auth strategies. Lets the harness exercise our
auth-policy gate (lab.oac_concierge.auth.authenticate_oac) against
realistic failure modes:

  - client_credentials against IDCS → 401 invalid_grant
  - client_credentials against Identity Domains → 400 unsupported_grant_type
  - device_code from gov-cloud → MUST raise GovCloudAuthForbidden BEFORE network
  - auth_code with MFA → 302 redirect to MFA challenge
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab.oac_concierge.auth import authenticate_oac, AuthPolicyError, TenantProfile


IdpType = Literal["idcs", "identity_domains", "fusion_sso"]
TenantType = Literal["standalone", "embedded"]


@dataclass
class AuthResult:
    status_code: int                   # HTTP-like status
    error_code: str = ""               # OAuth error code (e.g. invalid_grant)
    payload: dict = field(default_factory=dict)
    redirect_url: str = ""


class GovCloudAuthForbidden(RuntimeError):
    """Raised when any auth flow targets oraclecloud.com from a gov-cloud tenant."""


@dataclass
class OACAuthMock:
    idp_type: IdpType
    mfa_enabled: bool
    tenant_type: TenantType
    gov_cloud: bool

    def token_endpoint(self, strategy: str) -> AuthResult:
        """Simulate the response from a real IdP token endpoint."""
        # Gov-cloud trap: refuse all external OAuth BEFORE any network simulation
        if self.gov_cloud:
            raise GovCloudAuthForbidden(
                f"gov-cloud tenant cannot call .oraclecloud.com — "
                f"strategy={strategy!r} blocked at policy layer"
            )

        if strategy == "client_credentials":
            if self.idp_type == "idcs":
                # IDCS legacy: 401 invalid_grant for app-only against user-context API
                return AuthResult(status_code=401, error_code="invalid_grant",
                                  payload={"error": "invalid_grant",
                                          "error_description":
                                          "client_credentials not permitted for OAC API"})
            elif self.idp_type == "identity_domains":
                # Identity Domains: 400 unsupported_grant_type
                return AuthResult(status_code=400,
                                  error_code="unsupported_grant_type",
                                  payload={"error": "unsupported_grant_type"})
            else:    # fusion_sso doesn't support client_credentials at all
                return AuthResult(status_code=400,
                                  error_code="unsupported_grant_type")

        if strategy == "device_code":
            # RFC 8628 successful initiation
            return AuthResult(status_code=200, payload={
                "device_code": "MOCK_DEVICE_CODE_abc123",
                "user_code": "ABCD-EFGH",
                "verification_uri": f"https://login.{self.idp_type}.example/device",
                "expires_in": 600,
                "interval": 5,
            })

        if strategy == "auth_code_pkce":
            if self.mfa_enabled:
                # 302 redirect to MFA challenge endpoint
                return AuthResult(status_code=302,
                                  redirect_url=f"https://login.{self.idp_type}.example/mfa")
            return AuthResult(status_code=200, payload={"code": "MOCK_AUTH_CODE_xyz"})

        if strategy == "rpa_fallback":
            return AuthResult(status_code=200,
                              payload={"note": "RPA degraded mode — out of scope for IdP mock"})

        return AuthResult(status_code=400, error_code="unknown_strategy")

    def authenticate_via_policy_gate(self, strategy: str) -> dict:
        """Run the strategy through our policy gate FIRST, then the IdP mock.
        Caller can chain: gate first, then network. Tests both layers."""
        tenant = TenantProfile(
            tenant_name=f"mock-{self.idp_type}",
            identity_provider=self.idp_type,
            mfa_enforced=self.mfa_enabled,
            is_government_cloud=self.gov_cloud,
        )
        # Policy gate
        result = authenticate_oac(tenant, strategy=strategy)
        # Token endpoint simulation (only if policy gate allowed)
        result["idp_response"] = self.token_endpoint(strategy).__dict__
        return result
