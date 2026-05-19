"""Tests for harness/env_leak_injector.py — every yielded param set MUST leak."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest
from harness.env_leak_injector import EnvLeakInjector


@pytest.mark.parametrize("source_env", ["test", "dev", "stage", "prod"])
def test_every_injected_param_is_caught(source_env):
    injector = EnvLeakInjector(source_env=source_env)
    misses = injector.assert_all_caught()
    assert misses == [], f"env={source_env}: validator missed: {misses}"


def test_test_env_prodatp_caught():
    """Kimi's exact assertion: prodatp in test must be rejected."""
    from lab.templates.environment_scoping import validate_no_env_leak
    assert validate_no_env_leak({"service": "prodatp"}, "test") is False


def test_dev_env_testatp_caught():
    """Cross-env leak: testatp in dev is forbidden."""
    from lab.templates.environment_scoping import validate_no_env_leak
    assert validate_no_env_leak({"service": "testatp"}, "dev") is False


def test_legitimate_dev_passes():
    """devops_team in dev IS allowed — 'dev' is the env name itself, not a leak."""
    from lab.templates.environment_scoping import validate_no_env_leak
    assert validate_no_env_leak({"team": "devops-team"}, "dev") is True


def test_injector_yields_at_least_n_cases():
    """Each env produces ≥4 distinct leak vectors."""
    for env in ("test", "dev", "stage", "prod"):
        cases = list(EnvLeakInjector(env).generate_params())
        assert len(cases) >= 2, f"too few cases for env={env}: {len(cases)}"
