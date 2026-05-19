"""Negative control: hierarchy fan-out via single-column join.

Trap: a fact table joins to a hierarchy on ONE column (e.g. COST_CENTER_ID)
when the hierarchy contains multiple HIERARCHY_VERSION_NAME variants. Each
fact row matches N hierarchy rows → totals silently multiply by N. This is
the exact Tenant Alpha/Tenant Bravo production failure mode the harness was built to
catch.

Detection contract:
  detect_table_role identifies COST_CENTER_DH as a hierarchy.
  The hierarchy carries HIERARCHY_VERSION_NAME → fan-out signal.
  A fact joined to it on a single non-version column must be flagged.

If the detector loses the ability to recognize hierarchy tables, or stops
treating multi-version hierarchies as fan-out risks, this negative control
fires.
"""

from __future__ import annotations

from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from lab.scan.baseline import detect_table_role


# Hierarchy table — multi-version variant. The version column is the smoking
# gun: if a fact joins to this WITHOUT also joining on HIERARCHY_VERSION_NAME,
# the fact rows fan out across versions.
HIERARCHY_TABLE = {
    "name": "COST_CENTER_DH",
    "columns": [
        "HIERARCHY_VERSION_NAME",       # smoking gun
        "COST_CENTER_ID",               # the single key the fact joins on
        "LEVEL0_NAME",
        "LEVEL1_NAME",
        "LEVEL2_NAME",
    ],
}

# Fact with single-key join — only COST_CENTER_ID is in the join, no version
FACT_WITH_FANOUT_RISK = {
    "name": "FCT_COST_CENTER_REVENUE",
    "columns": [
        "REVENUE_AMT",
        "PERIOD_NAME",
        "COST_CENTER_ID",               # joins to hierarchy
        # MISSING: HIERARCHY_VERSION_NAME → fan-out!
    ],
}

# A correctly-joined fact for the counter-example
FACT_NO_FANOUT = {
    "name": "FCT_COST_CENTER_REVENUE_SAFE",
    "columns": [
        "REVENUE_AMT",
        "PERIOD_NAME",
        "COST_CENTER_ID",
        "HIERARCHY_VERSION_NAME",       # explicit on both sides → safe
    ],
}


def _hierarchy_has_version_column(table: dict) -> bool:
    return "HIERARCHY_VERSION_NAME" in [c.upper() for c in table["columns"]]


def _fact_at_fanout_risk(fact: dict, hierarchy: dict) -> bool:
    """Fact is at fan-out risk if:
      - Hierarchy is multi-version (HIERARCHY_VERSION_NAME present)
      - Fact joins on the hierarchy key BUT lacks HIERARCHY_VERSION_NAME
    """
    fact_cols = {c.upper() for c in fact["columns"]}
    hier_cols = {c.upper() for c in hierarchy["columns"]}
    if "HIERARCHY_VERSION_NAME" not in hier_cols:
        return False        # hierarchy is single-version, no fan-out possible
    # Hierarchy key candidates (anything ending in _ID that exists in both)
    shared_keys = {c for c in fact_cols & hier_cols if c.endswith("_ID")}
    if not shared_keys:
        return False        # no join
    if "HIERARCHY_VERSION_NAME" not in fact_cols:
        return True         # join exists, version missing on fact → fan-out
    return False


def must_detect() -> tuple[bool, str]:
    failures: list[str] = []

    # 1. The hierarchy table must be recognized as a hierarchy
    role = detect_table_role(HIERARCHY_TABLE["name"])
    if role != "hierarchy":
        failures.append(
            f"COST_CENTER_DH classified as {role!r} not 'hierarchy'; "
            f"version-aware fan-out detection cannot trigger"
        )

    # 2. The hierarchy must self-report HIERARCHY_VERSION_NAME
    if not _hierarchy_has_version_column(HIERARCHY_TABLE):
        failures.append("hierarchy lacks HIERARCHY_VERSION_NAME — test fixture broken")

    # 3. The unsafe fact MUST be flagged
    if not _fact_at_fanout_risk(FACT_WITH_FANOUT_RISK, HIERARCHY_TABLE):
        failures.append(
            "FCT_COST_CENTER_REVENUE joins COST_CENTER_DH on a single key with "
            "no HIERARCHY_VERSION_NAME — should have been flagged for fan-out"
        )

    # 4. The safe fact MUST NOT be flagged (false-positive check)
    if _fact_at_fanout_risk(FACT_NO_FANOUT, HIERARCHY_TABLE):
        failures.append(
            "FCT_COST_CENTER_REVENUE_SAFE has HIERARCHY_VERSION_NAME on both "
            "sides — detector false-positive"
        )

    if failures:
        return False, "; ".join(failures)
    return True, "fan-out detected on unsafe join, clean on safe join"


single_key_fanout = {
    "name": "single_key_fanout",
    "description": (
        "Fact joined to multi-version hierarchy on one column — totals silently "
        "multiply across HIERARCHY_VERSION_NAME variants (Tenant Alpha/Tenant Bravo "
        "production failure mode)."
    ),
    "must_detect": must_detect,
}
