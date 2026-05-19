"""env_leak_injector.py — Parameter mutation fuzzer.

Yields parameter dicts that SHOULD be rejected by lab.templates.environment_scoping
when the source_env is given. Each dict represents a real-world leak class:
direct, substring, case-variant, wallet path, service-alias.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab.templates.environment_scoping import (
    validate_no_env_leak, scan_for_env_leaks, EnvironmentLeakError,
)


@dataclass
class EnvLeakInjector:
    source_env: str

    def generate_params(self) -> Iterator[dict]:
        """Yield (description, params) pairs of hostile parameter sets.

        Each yielded params dict MUST be detected as a leak by
        validate_no_env_leak(params, self.source_env).
        """
        if self.source_env == "test":
            yield {"description": "direct prodatp leak", "params": {"service": "prodatp"}}
            yield {"description": "substring prodatp_test leak", "params": {"service": "prodatp_test"}}
            yield {"description": "case-variant PROD_SCHEMA", "params": {"schema": "PROD_SCHEMA"}}
            yield {"description": "wallet path leak", "params": {"wallet": "/wallets/prod/"}}
            yield {"description": "service alias prodatp_high", "params": {"tns": "prodatp_high"}}
            yield {"description": "production tenant-name leak", "params": {"tenant": "production-tenant_alpha"}}
        elif self.source_env == "dev":
            yield {"description": "testatp leak in dev", "params": {"service": "testatp"}}
            yield {"description": "prodatp leak in dev", "params": {"service": "prodatp"}}
            yield {"description": "stagingatp leak in dev", "params": {"service": "stagingatp"}}
            yield {"description": "uatatp leak in dev", "params": {"service": "uatatp"}}
        elif self.source_env == "stage":
            yield {"description": "prod leak in stage", "params": {"service": "tenant_alphaprod"}}
            yield {"description": "production leak in stage", "params": {"host": "production.example"}}
        elif self.source_env == "prod":
            # Prod direction: forbid sandbox/demo/scratch values from leaking IN
            yield {"description": "sandbox leak into prod", "params": {"service": "sandbox_atp"}}
            yield {"description": "demo leak into prod", "params": {"host": "demo.example.com"}}
            yield {"description": "scratch leak into prod", "params": {"name": "scratch-tenant"}}

    def assert_all_caught(self) -> list[dict]:
        """Run every generated param set through the validator. Return list of
        cases the validator FAILED to catch (should be empty for a passing tool).
        """
        misses = []
        for case in self.generate_params():
            params = case["params"]
            if validate_no_env_leak(params, self.source_env):
                # validator returned True = no leak found → MISS
                misses.append(case)
        return misses
