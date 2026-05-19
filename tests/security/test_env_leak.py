"""Security #5 — environment leak prevention.

Kimi's required test:
    def test_prodatp_in_test_rejected():
        assert validate_no_env_leak({'service': 'prodatp'}, 'test') is False
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest
from lab.templates.environment_scoping import (
    validate_no_env_leak, scan_for_env_leaks, assert_no_env_leak,
    EnvironmentLeakError, FORBIDDEN_ENV_LEAKS,
)


def test_prodatp_in_test_rejected():
    """Kimi's exact test."""
    assert validate_no_env_leak({"service": "prodatp"}, "test") is False


def test_prod_string_in_dev_rejected():
    """Any 'prod' substring leaks into a dev params file."""
    assert validate_no_env_leak({"service": "tenant_alphaprod_high"}, "dev") is False


def test_production_string_rejected():
    assert validate_no_env_leak({"connect": "production-host:1521"}, "test") is False


def test_legitimate_dev_passes():
    """Service name that contains 'dev' but for dev target is fine."""
    assert validate_no_env_leak({"service": "tenant_alphadev_medium"}, "dev") is True


def test_devops_passes():
    """'devops' contains 'dev' but is allowed in dev (it's a real word, not a marker)."""
    # FORBIDDEN list for 'dev' includes 'prod', 'production', 'testatp', 'prodatp'
    # NOT 'dev' itself. So a value containing 'devops' is safe.
    assert validate_no_env_leak({"team": "devops-team"}, "dev") is True


def test_case_insensitive():
    """Case-insensitive matching."""
    assert validate_no_env_leak({"service": "PRODATP"}, "test") is False
    assert validate_no_env_leak({"service": "ProdAtp"}, "test") is False


def test_non_string_params_ignored():
    """Numeric / dict / bool param values are skipped."""
    assert validate_no_env_leak({"port": 1521, "active": True}, "dev") is True


def test_multiple_violations_reported():
    """All leaks reported, not just first."""
    violations = scan_for_env_leaks(
        {"service": "prodatp", "host": "production.example.com"},
        "test",
    )
    assert len(violations) == 2


def test_assert_raises():
    with pytest.raises(EnvironmentLeakError, match="prodatp"):
        assert_no_env_leak({"service": "prodatp"}, "test")


def test_empty_params_passes():
    assert validate_no_env_leak({}, "dev") is True
    assert scan_for_env_leaks({}, "dev") == []


def test_unknown_env_no_check():
    """An env not in FORBIDDEN_ENV_LEAKS returns no violations (caller validates)."""
    assert scan_for_env_leaks({"service": "prodatp"}, "unknown_env") == []


def test_forbidden_immutable():
    """FORBIDDEN_ENV_LEAKS is a dict but its lists should not be mutated at runtime.
    We test that the module-level dict still has the canonical entries."""
    assert "prodatp" in FORBIDDEN_ENV_LEAKS["test"]
    assert "prod" in FORBIDDEN_ENV_LEAKS["dev"]
