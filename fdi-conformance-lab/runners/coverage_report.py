"""coverage_report.py — What this certificate ACTUALLY tested.

ChatGPT 2026-05-18: a green certificate without coverage detail is theater.
Anyone reading it needs to see:
  - which industries were simulated
  - how many objects were classified
  - which Oracle-seeded prefixes were hit by at least one pack
  - which customer-custom prefixes were exercised
  - which dialect traps the lint covered
  - which permission scenarios the grant-creep gate covered
  - which environments the env-leak injector covered
  - which negative controls are present

Output: a `coverage` dict embedded in the certificate metadata + a
human-readable markdown table in the certificate body.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

LAB_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = LAB_ROOT.parent
sys.path.insert(0, str(REPO_ROOT))

from lab.scan.baseline import (
    ORACLE_SEEDED_TABLE_PREFIXES, CUSTOMER_CUSTOM_PREFIXES,
)


def _industry_of(pack_id: str, expected_blob: dict) -> str:
    return expected_blob.get("industry", pack_id.split("_")[0])


def _prefixes_seen(names: list[str], catalog: tuple[str, ...]) -> set[str]:
    """Which catalog prefixes match at least one name in this scan?"""
    hit = set()
    for n in names:
        upper = n.upper()
        for p in catalog:
            if upper.startswith(p):
                hit.add(p)
                break
    return hit


def build_coverage(pack_ids: list[str]) -> dict:
    """Inspect every pack's expected.json + DDL and build a coverage dict.

    Returns a dict suitable for embedding into the certificate metadata.
    Counts are honest and quote the actual data the lab held when the
    certificate was issued.
    """
    industries: set[str] = set()
    pack_count = 0
    total_objects = 0
    all_names: set[str] = set()
    seeded_categories: dict[str, int] = {"is_seeded": 0, "is_legacy_obia": 0,
                                          "is_lifecycle": 0}
    must_exclude_count = 0
    must_parameterize_count = 0
    must_manual_review_count = 0
    must_detect_fanout_count = 0
    must_not_leak_tokens: set[str] = set()

    for pid in pack_ids:
        expected_path = LAB_ROOT / "expected" / f"{pid}.expected.json"
        if not expected_path.exists():
            continue
        blob = json.loads(expected_path.read_text())
        pack_count += 1
        industries.add(_industry_of(pid, blob))
        names = list(blob.get("expected_origins", {}).keys())
        all_names.update(names)
        total_objects += len(names)
        seeded_categories["is_seeded"] += len(blob.get("is_seeded", []))
        seeded_categories["is_legacy_obia"] += len(blob.get("is_legacy_obia", []))
        seeded_categories["is_lifecycle"] += len(blob.get("is_lifecycle", []))
        must_exclude_count += len(blob.get("must_exclude", []))
        must_parameterize_count += len(blob.get("must_parameterize", []))
        must_manual_review_count += len(blob.get("must_manual_review", []))
        must_detect_fanout_count += len(blob.get("must_detect_fanout", []))
        for t in blob.get("must_not_leak", []):
            must_not_leak_tokens.add(t)

    # Prefix coverage — which catalog entries were hit by ≥1 pack?
    seeded_hit = _prefixes_seen(sorted(all_names), ORACLE_SEEDED_TABLE_PREFIXES)
    custom_hit = _prefixes_seen(sorted(all_names), CUSTOMER_CUSTOM_PREFIXES)

    # Static counts from harness modules (these don't change pack-by-pack)
    try:
        from harness.dialect_torture import DIALECT_TRAPS
        dialect_count = len(DIALECT_TRAPS)
        dialect_names = [t["name"] for t in DIALECT_TRAPS]
    except ImportError:
        dialect_count = 0
        dialect_names = []
    try:
        from harness.permission_matrix import SCENARIOS, RAW_ORACLE_SCENARIOS
        perm_scenarios = len(SCENARIOS)
        raw_perm_scenarios = len(RAW_ORACLE_SCENARIOS)
    except ImportError:
        perm_scenarios = 0
        raw_perm_scenarios = 0

    # Negative controls
    try:
        sys.path.insert(0, str(LAB_ROOT))
        from negative_controls import NEGATIVE_CONTROLS
        neg_controls = [c["name"] for c in NEGATIVE_CONTROLS]
    except ImportError:
        neg_controls = []

    # Oracle-only lint patterns
    try:
        from lab.introspect.lint_oracle_dialect import _ORACLE_ONLY_PATTERNS
        lint_pattern_count = len(_ORACLE_ONLY_PATTERNS)
    except ImportError:
        lint_pattern_count = 0

    return {
        "packs_scored": pack_count,
        "industries_simulated": sorted(industries),
        "industry_count": len(industries),
        "total_objects_classified": total_objects,
        "distinct_objects": len(all_names),
        "seeded_prefixes_hit": sorted(seeded_hit),
        "seeded_prefixes_in_catalog": len(ORACLE_SEEDED_TABLE_PREFIXES),
        "seeded_prefix_coverage_pct": round(
            100 * len(seeded_hit) / max(len(ORACLE_SEEDED_TABLE_PREFIXES), 1), 1),
        "custom_prefixes_hit": sorted(custom_hit),
        "custom_prefixes_in_catalog": len(CUSTOMER_CUSTOM_PREFIXES),
        "custom_prefix_coverage_pct": round(
            100 * len(custom_hit) / max(len(CUSTOMER_CUSTOM_PREFIXES), 1), 1),
        "expected_seeded_calls": seeded_categories["is_seeded"],
        "expected_legacy_obia_calls": seeded_categories["is_legacy_obia"],
        "expected_lifecycle_calls": seeded_categories["is_lifecycle"],
        "must_exclude_objects": must_exclude_count,
        "must_parameterize_objects": must_parameterize_count,
        "must_manual_review_objects": must_manual_review_count,
        "must_detect_fanout_objects": must_detect_fanout_count,
        "tenant_secret_tokens_guarded": sorted(must_not_leak_tokens),
        "dialect_traps_exercised": dialect_count,
        "dialect_trap_names": dialect_names,
        "oracle_only_lint_patterns": lint_pattern_count,
        "permission_scenarios": perm_scenarios,
        "raw_oracle_permission_scenarios": raw_perm_scenarios,
        "negative_controls_present": neg_controls,
        "negative_control_count": len(neg_controls),
    }


COVERAGE_WARNING_THRESHOLD_PCT = 50.0  # below this, surface a visible warning


def coverage_warnings(cov: dict) -> list[str]:
    """Return human-readable coverage warnings that should appear on the
    certificate. Empty list = coverage is wide enough not to flag.

    ChatGPT 2026-05-18 explicit instruction: do not bury low coverage. If
    seeded prefix catalog coverage is under 50%, the certificate must say so
    out loud — not as a hidden detail but as a warning section."""
    warnings: list[str] = []
    if cov["seeded_prefix_coverage_pct"] < COVERAGE_WARNING_THRESHOLD_PCT:
        warnings.append(
            f"**Coverage warning** — seeded prefix catalog coverage in the "
            f"current pack set is **{cov['seeded_prefix_coverage_pct']}%** "
            f"({len(cov['seeded_prefixes_hit'])} of "
            f"{cov['seeded_prefixes_in_catalog']} catalog entries hit). "
            f"This does NOT fail certification — the wrapped-seeded negative "
            f"control (`seeded_disguised_as_custom`) covers the structural "
            f"trap regardless of which specific prefix names are present in "
            f"the pack corpus. But future tenant packs should expand seeded "
            f"prefix coverage; see backlog item: \"add 10+ seeded-pattern "
            f"fixtures across new industries without inflating false "
            f"positives.\""
        )
    if cov["custom_prefix_coverage_pct"] < COVERAGE_WARNING_THRESHOLD_PCT:
        warnings.append(
            f"**Coverage warning** — customer-custom prefix catalog coverage "
            f"is **{cov['custom_prefix_coverage_pct']}%** "
            f"({len(cov['custom_prefixes_hit'])} of "
            f"{cov['custom_prefixes_in_catalog']} catalog entries hit). "
            f"Tenant packs use a deliberately narrow custom-prefix vocabulary; "
            f"expand if a new client engagement introduces unfamiliar prefix "
            f"conventions."
        )
    return warnings


def coverage_to_markdown(cov: dict) -> list[str]:
    """Render coverage as a markdown section. Returns lines (no leading '#')."""
    lines = []
    # Surface coverage warnings BEFORE the table so a reviewer sees them
    # without scrolling through 15 rows of green checkmarks first.
    warnings = coverage_warnings(cov)
    if warnings:
        lines += ["## ⚠️ Coverage warnings", ""]
        for w in warnings:
            lines.append(f"- {w}")
        lines.append("")
    lines += [
        "## Coverage (what this certificate actually exercised)",
        "",
        "ChatGPT 2026-05-18: a green certificate without coverage detail is "
        "theater. The numbers below quote the actual data the lab held at "
        "issue time. Industry/prefix coverage is honest: each row says exactly "
        "what was tested and what wasn't.",
        "",
        "| Dimension | Value |",
        "|-----------|-------|",
        f"| Packs scored | {cov['packs_scored']} |",
        f"| Industries simulated | {cov['industry_count']} ({', '.join(cov['industries_simulated'])}) |",
        f"| Distinct objects classified | {cov['distinct_objects']} |",
        f"| Total object-classifications | {cov['total_objects_classified']} |",
        f"| Oracle-seeded prefixes hit | {len(cov['seeded_prefixes_hit'])} / "
            f"{cov['seeded_prefixes_in_catalog']} catalog "
            f"({cov['seeded_prefix_coverage_pct']}%) |",
        f"| Customer-custom prefixes hit | {len(cov['custom_prefixes_hit'])} / "
            f"{cov['custom_prefixes_in_catalog']} catalog "
            f"({cov['custom_prefix_coverage_pct']}%) |",
        f"| `must_exclude` objects | {cov['must_exclude_objects']} |",
        f"| `must_parameterize` objects | {cov['must_parameterize_objects']} |",
        f"| `must_manual_review` objects | {cov['must_manual_review_objects']} |",
        f"| `must_detect_fanout` objects | {cov['must_detect_fanout_objects']} |",
        f"| Tenant-secret tokens guarded | {len(cov['tenant_secret_tokens_guarded'])} |",
        f"| Dialect traps exercised | {cov['dialect_traps_exercised']} |",
        f"| Oracle-only lint patterns | {cov['oracle_only_lint_patterns']} |",
        f"| Permission scenarios | {cov['permission_scenarios']} (+{cov['raw_oracle_permission_scenarios']} raw-Oracle row scenarios) |",
        f"| Negative controls present | {cov['negative_control_count']} ({', '.join(cov['negative_controls_present']) or 'none'}) |",
        "",
        "### Seeded prefixes hit by at least one pack",
        "",
        ", ".join(f"`{p}`" for p in cov["seeded_prefixes_hit"]) or "_(none)_",
        "",
        "### Customer-custom prefixes hit by at least one pack",
        "",
        ", ".join(f"`{p}`" for p in cov["custom_prefixes_hit"]) or "_(none)_",
        "",
    ]
    return lines


if __name__ == "__main__":
    packs = sorted(p.stem.replace(".expected", "")
                  for p in (LAB_ROOT / "expected").glob("*.expected.json"))
    cov = build_coverage(packs)
    print(json.dumps(cov, indent=2))
