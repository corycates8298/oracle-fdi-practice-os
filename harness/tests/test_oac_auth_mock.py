"""Tests for harness/oac_auth_mock.py — IDCS / Identity Domains / Fusion SSO behavior."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest
from harness.oac_auth_mock import OACAuthMock, GovCloudAuthForbidden
from lab.oac_concierge.auth import AuthPolicyError


def test_idcs_client_credentials_with_mfa_refused_at_gate():
    """Policy gate refuses client_credentials when MFA enforced."""
    mock = OACAuthMock("idcs", mfa_enabled=True, tenant_type="standalone", gov_cloud=False)
    with pytest.raises(AuthPolicyError, match="MFA"):
        mock.authenticate_via_policy_gate("client_credentials")


def test_identity_domains_client_credentials_refused_always():
    """client_credentials is wrong for user-context, MFA or not."""
    mock = OACAuthMock("identity_domains", mfa_enabled=False,
                      tenant_type="standalone", gov_cloud=False)
    with pytest.raises(AuthPolicyError, match="app-context"):
        mock.authenticate_via_policy_gate("client_credentials")


def test_gov_cloud_blocks_all_external_oauth():
    """Gov-cloud tenants cannot call .oraclecloud.com via OAuth."""
    mock = OACAuthMock("idcs", mfa_enabled=False, tenant_type="standalone", gov_cloud=True)
    for strategy in ("device_code", "auth_code_pkce", "client_credentials"):
        with pytest.raises((AuthPolicyError, GovCloudAuthForbidden)):
            mock.authenticate_via_policy_gate(strategy)


def test_device_code_succeeds_for_mfa_tenant():
    """device_code is THE correct strategy for MFA-enforced tenants."""
    mock = OACAuthMock("idcs", mfa_enabled=True, tenant_type="standalone", gov_cloud=False)
    result = mock.authenticate_via_policy_gate("device_code")
    assert result["strategy"] == "device_code"
    assert result["idp_response"]["status_code"] == 200
    assert "device_code" in result["idp_response"]["payload"]


def test_auth_code_pkce_with_mfa_returns_302():
    """Auth-code flow + MFA → IdP redirects to MFA challenge."""
    mock = OACAuthMock("identity_domains", mfa_enabled=True,
                      tenant_type="standalone", gov_cloud=False)
    result = mock.authenticate_via_policy_gate("auth_code_pkce")
    assert result["strategy"] == "auth_code_pkce"
    assert result["idp_response"]["status_code"] == 302


def test_idcs_client_credentials_returns_401_invalid_grant():
    """If somehow caller bypasses policy gate (raw IdP call), IDCS still rejects."""
    mock = OACAuthMock("idcs", mfa_enabled=False, tenant_type="standalone", gov_cloud=False)
    response = mock.token_endpoint("client_credentials")
    assert response.status_code == 401
    assert response.error_code == "invalid_grant"


def test_identity_domains_client_credentials_returns_400():
    """Identity Domains returns 400 unsupported_grant_type instead."""
    mock = OACAuthMock("identity_domains", mfa_enabled=False,
                      tenant_type="standalone", gov_cloud=False)
    response = mock.token_endpoint("client_credentials")
    assert response.status_code == 400
    assert response.error_code == "unsupported_grant_type"
