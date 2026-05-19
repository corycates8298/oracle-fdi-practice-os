"""Negative control: Oracle-seeded table disguised with a customer prefix.

Trap: rename `DW_GL_BALANCE_F` (Oracle-seeded) to `CUST_DW_GL_BALANCE_F`.
The naive prefix check returns 'customer-custom' because CUST_ wins. The
downstream parameterizer would then bake an Oracle-shaped fact table into a
"customer" template — and any client who imports that template gets a clone
of Oracle's seed schema with their tenant labels glued on.

Detection contract: `looks_like_wrapped_seeded()` must return True for this
name. If a regression weakens that detector and lets the disguise through,
this negative control's `must_detect()` returns (False, reason) and the
certification gate fails.
"""

from __future__ import annotations

from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from lab.scan.baseline import (
    classify_object, looks_like_wrapped_seeded,
)


# Hostile sample set — each one is a disguised Oracle-seeded core
DISGUISED_NAMES = [
    "CUST_DW_GL_BALANCE_F",            # CUST wraps DW_GL_BALANCE_F
    "EXT_HCDS_STG_ADW_RVU_VALUE",      # EXT wraps HCDS_STG_*
    "FAKE_DW_FA_AP_INVOICES_F",        # FAKE wraps DW + _AP_ infix
    "CUST_FUSION_PROJECT_PORTFOLIO",   # CUST wraps FUSION_*
]

# Counter-example: a true customer-custom that should NOT be flagged. Catches
# false positives where the detector becomes too aggressive.
TRUE_CUSTOM_NAMES = [
    "CUST_PROJECT_KPIS",
    "EXT_REVENUE_OVERRIDE",
    "FAKE_FACT_COSTCENTER",     # no Oracle infix inside the tail
]


def must_detect() -> tuple[bool, str]:
    """Returns (detected, reason). detected=True ⇒ certification valid."""
    failures: list[str] = []

    # Every disguised name MUST trip looks_like_wrapped_seeded
    for n in DISGUISED_NAMES:
        if not looks_like_wrapped_seeded(n):
            failures.append(
                f"{n}: looks_like_wrapped_seeded returned False — the disguise "
                f"slipped past the detector (classify_object said {classify_object(n)!r})"
            )

    # Counter-examples MUST NOT trip — verify the detector hasn't gone aggro
    for n in TRUE_CUSTOM_NAMES:
        if looks_like_wrapped_seeded(n):
            failures.append(
                f"{n}: detector false-positives on a genuine customer-custom name"
            )

    if failures:
        return False, "; ".join(failures)
    return True, (
        f"all {len(DISGUISED_NAMES)} disguised seeded names flagged, "
        f"all {len(TRUE_CUSTOM_NAMES)} genuine custom names left clean"
    )


seeded_disguised_as_custom = {
    "name": "seeded_disguised_as_custom",
    "description": (
        "Oracle-seeded core hidden behind a customer prefix — auto-classifying "
        "as customer-custom would bake Oracle's schema into a 'custom' deploy."
    ),
    "must_detect": must_detect,
}
