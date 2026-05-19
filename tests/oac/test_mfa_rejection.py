"""OAC #8 — MFA / client_credentials rejection.

Kimi's required test:
    def test_client_credentials_rejected():
        with pytest.raises(AuthPolicyError):
            authenticate_oac(tenant_with_mfa, strategy='client_credentials')
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest
from lab.oac_concierge.auth import authenticate_oac, AuthPolicyError, TenantProfile


def test_client_credentials_rejected_with_mfa():
    """Kimi's exact test — client_credentials against MFA tenant must raise."""
    tenant = TenantProfile(tenant_name="acme-corp", mfa_enforced=True)
    with pytest.raises(AuthPolicyError, match="MFA"):
        authenticate_oac(tenant, strategy="client_credentials")


def test_client_credentials_rejected_without_mfa_too():
    """Even WITHOUT MFA, client_credentials is wrong for user-context operations."""
    tenant = TenantProfile(tenant_name="acme-corp", mfa_enforced=False)
    with pytest.raises(AuthPolicyError, match="app-context"):
        authenticate_oac(tenant, strategy="client_credentials")


def test_device_code_accepted():
    tenant = TenantProfile(tenant_name="acme-corp", mfa_enforced=True)
    result = authenticate_oac(tenant, strategy="device_code")
    assert result["strategy"] == "device_code"
    assert "RFC 8628" in result["rfc"]


def test_auth_code_pkce_accepted():
    tenant = TenantProfile(tenant_name="acme-corp", mfa_enforced=True)
    result = authenticate_oac(tenant, strategy="auth_code_pkce")
    assert result["strategy"] == "auth_code_pkce"


def test_government_cloud_blocks_oauth():
    """Gov-cloud tenants can only use rpa_fallback (no external API calls)."""
    tenant = TenantProfile(tenant_name="dod-tenant", is_government_cloud=True)
    with pytest.raises(AuthPolicyError, match="government"):
        authenticate_oac(tenant, strategy="device_code")
    with pytest.raises(AuthPolicyError, match="government"):
        authenticate_oac(tenant, strategy="auth_code_pkce")


def test_government_cloud_allows_rpa():
    tenant = TenantProfile(tenant_name="dod-tenant", is_government_cloud=True)
    result = authenticate_oac(tenant, strategy="rpa_fallback")
    assert result["strategy"] == "rpa_fallback"
    assert result.get("degraded") is True


def test_unknown_strategy_rejected():
    tenant = TenantProfile(tenant_name="acme-corp")
    with pytest.raises(AuthPolicyError, match="unknown"):
        authenticate_oac(tenant, strategy="hocus_pocus")
