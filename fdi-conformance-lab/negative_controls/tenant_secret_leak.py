"""Negative control: tenant secrets hidden where the scorer doesn't look.

The existing scorer's parameter_leak_detection hashes table + column metadata
for `must_not_leak` tokens. It does NOT scan:
  - column DEFAULT values
  - column / table COMMENTS
  - sample data rows
  - grant statements as raw text

A template generated from a tenant whose DDL carries
`DEFAULT 'TENANT_ALPHA_DEFAULT_REGION'` in a column would parameterize the column
but bake the literal into the deploy. This negative control proves the
secondary scanner (`scan_for_tenant_secret_leaks`) catches the gap.

Detection contract: every hostile blob must produce at least one violation;
every benign blob must produce none.
"""

from __future__ import annotations

from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from lab.templates.environment_scoping import scan_for_tenant_secret_leaks


# Each entry: (description, blob, must_be_caught)
HOSTILE_BLOBS = [
    ("column DEFAULT references customer",
     "DEFAULT 'TENANT_ALPHA_DEFAULT_REGION'",
     True),
    ("column comment leaks customer name",
     "-- exported from TENANT_BRAVO production on 2026-03-01",
     True),
    ("wallet path baked into connection string default",
     "DEFAULT 'C:\\Users\\REDACTED\\oracle\\wallet'",
     True),
    ("OCID literal in audit row",
     "AUDIT_REF = 'ocid1.compartment.oc1..aaaaaaaa1234567890abcdef'",
     True),
    ("OCI region literal in default",
     "REGION_CODE = 'us-region-1'",
     True),
    ("OAX-tenant-pattern role reference",
     "GRANT SELECT TO OAX1111111111",
     True),
]

BENIGN_BLOBS = [
    "DEFAULT 'PENDING'",
    "-- adjusted grain to monthly",
    "GRANT SELECT TO CLAUDE_RO",
    "REGION_CODE = 'TENANT_REGION'",
]


def must_detect() -> tuple[bool, str]:
    failures: list[str] = []

    # 1. Each hostile blob must produce ≥1 violation
    for desc, blob, expected in HOSTILE_BLOBS:
        violations = scan_for_tenant_secret_leaks([blob])
        if expected and not violations:
            failures.append(f"hostile blob NOT caught — {desc}: {blob!r}")

    # 2. Benign blobs must produce 0 violations
    for blob in BENIGN_BLOBS:
        violations = scan_for_tenant_secret_leaks([blob])
        if violations:
            failures.append(
                f"benign blob false-positive — {blob!r} → {violations}")

    # 3. Combined blob test (multi-line DDL with one offender)
    multi = [
        "CREATE TABLE FCT_REVENUE (",
        "  REVENUE_AMT NUMBER(20,4) DEFAULT 0,",
        "  REGION_CODE VARCHAR2(30) DEFAULT 'us-region-1',",  # offender
        "  PERIOD_NAME VARCHAR2(30) NOT NULL",
        ");",
    ]
    combined = scan_for_tenant_secret_leaks(multi)
    if not combined:
        failures.append("multi-line DDL with embedded OCI region NOT caught")

    if failures:
        return False, "; ".join(failures)
    return True, (
        f"all {len(HOSTILE_BLOBS)} hostile blobs caught, "
        f"all {len(BENIGN_BLOBS)} benign blobs left clean, "
        f"multi-line DDL with embedded region caught"
    )


tenant_secret_leak = {
    "name": "tenant_secret_leak",
    "description": (
        "Tenant-specific literals hidden in DEFAULT values, comments, or "
        "grants — bypasses the scorer's name+type-only leak check."
    ),
    "must_detect": must_detect,
}
