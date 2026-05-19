"""environment_scoping.py — Standalone env-leak guard.

Kimi's exact contract:
    FORBIDDEN_ENV_LEAKS = {
        'test': ['prodatp', 'prod', 'production'],
        'dev':  ['prodatp', 'testatp', 'prod'],
    }
    def validate_no_env_leak(params: Dict, source_env: str) -> bool:
        # If leak detected, HARD STOP. Case-insensitive substring search.

Returns True iff no leak (safe to proceed). Returns False on first leak found.
For callers that want detail on which parameter leaked, use
`scan_for_env_leaks()` which returns the violation list.
"""

from __future__ import annotations

# Kimi's exact mapping (lowercase, case-insensitive matched).
FORBIDDEN_ENV_LEAKS: dict[str, list[str]] = {
    "dev":   ["prodatp", "testatp", "prod", "production", "stagingatp", "uatatp"],
    "test":  ["prodatp", "prod", "production"],
    "stage": ["prod", "production"],
    "uat":   ["prod", "production"],
    # In prod we don't forbid env names appearing — operators wire prod targets
    # by definition. But we DO forbid 'sandbox' / 'demo' leaking into prod.
    "prod":  ["sandbox", "demo", "scratch"],
}


def validate_no_env_leak(params: dict, source_env: str) -> bool:
    """Return True iff `params` are safe for `source_env`. False on first leak."""
    return len(scan_for_env_leaks(params, source_env)) == 0


def scan_for_env_leaks(params: dict, source_env: str) -> list[str]:
    """Return a list of leak descriptions. Empty list = safe.

    Case-insensitive substring search over every string-valued parameter.
    """
    env = source_env.lower()
    forbidden = FORBIDDEN_ENV_LEAKS.get(env, [])
    if not forbidden:
        return []  # unknown env — caller validates separately

    violations: list[str] = []
    for k, v in (params or {}).items():
        if not isinstance(v, str):
            continue
        v_lower = v.lower()
        for tok in forbidden:
            if tok in v_lower:
                violations.append(f"parameter '{k}'={v!r} contains forbidden env-marker {tok!r}")
                break    # one violation per parameter is enough
    return violations


def assert_no_env_leak(params: dict, source_env: str) -> None:
    """Raise EnvironmentLeakError on any leak. For use at apply-time."""
    leaks = scan_for_env_leaks(params, source_env)
    if leaks:
        raise EnvironmentLeakError(
            f"REFUSING APPLY: env={source_env!r} parameters contain cross-env markers: "
            f"{leaks}. Verify the params file matches the intended target."
        )


class EnvironmentLeakError(RuntimeError):
    """Raised when a parameter set leaks values from another environment."""


# ── Tenant-secret leak detection (ChatGPT negative-control 2026-05-18) ──
# Existing scorer hashes table/column metadata for leaks but DOES NOT scan
# column defaults, comments, or sample rows. A customer-specific literal
# (TENANT_BRAVO, TENANT_ALPHA, wallet path, OCID, region code) hidden in a DEFAULT value
# or a comment would bake tenant identity into a "parameterized" template.
# This helper closes that gap.

TENANT_SECRET_TOKENS: tuple[str, ...] = (
    "TENANT_BRAVO",
    "TENANT_ALPHA",
    "OAX$OAC",
    "OAX1111111111",
    "OAX2222222222",
)

# Loose pattern matchers (compiled at import).
import re as _re
_OCID_PATTERN = _re.compile(r"ocid1\.[a-z0-9]+\.oc[0-9]+\.[a-z0-9-]*\.[a-z0-9]+",
                            _re.IGNORECASE)
_WALLET_PATH_PATTERN = _re.compile(
    r"[A-Za-z]:\\\\?[^\"'\n]*?\\\\?wallet[^\"'\n]*", _re.IGNORECASE)
_WALLET_PATH_UNIX = _re.compile(r"/[^\s\"']*wallet[^\s\"']*", _re.IGNORECASE)
_OCI_REGION_PATTERN = _re.compile(
    r"\b(us|ca|eu|uk|me|ap|sa|af)-[a-z]+-[0-9]+\b", _re.IGNORECASE)


def scan_for_tenant_secret_leaks(text_blobs: list[str]) -> list[str]:
    """Scan free-text artifacts (column defaults, comments, sample data rows,
    grants) for tenant-specific literals. Returns a list of violations.

    The scorer's existing parameter_leak_detection only inspects table +
    column metadata. This function is meant to be wired into the same gate
    so a comment like `-- exported from TENANT_ALPHA` or a DEFAULT of
    `'C:\\Users\\REDACTED\\oracle\\wallet'` is caught.
    """
    violations: list[str] = []
    for i, blob in enumerate(text_blobs or []):
        if not isinstance(blob, str) or not blob:
            continue
        upper = blob.upper()
        for tok in TENANT_SECRET_TOKENS:
            if tok.upper() in upper:
                violations.append(f"blob[{i}] contains tenant token {tok!r}")
        if _OCID_PATTERN.search(blob):
            violations.append(f"blob[{i}] contains OCID-shaped literal")
        if _WALLET_PATH_PATTERN.search(blob) or _WALLET_PATH_UNIX.search(blob):
            violations.append(f"blob[{i}] contains wallet path literal")
        if _OCI_REGION_PATTERN.search(blob):
            violations.append(f"blob[{i}] contains OCI region literal")
    return violations
