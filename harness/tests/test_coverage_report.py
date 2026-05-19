"""Tests for the certificate coverage report.

ChatGPT 2026-05-18: a certificate without coverage is theater. These tests
pin the contract so the coverage block on every future certificate quotes
honest numbers (not synthesized claims).
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "fdi-conformance-lab" / "runners"))

import pytest
from coverage_report import build_coverage, coverage_to_markdown

LAB_ROOT = Path(__file__).resolve().parents[2] / "fdi-conformance-lab"
PACK_IDS = sorted(p.stem.replace(".expected", "")
                  for p in (LAB_ROOT / "expected").glob("*.expected.json"))


@pytest.fixture(scope="module")
def coverage():
    return build_coverage(PACK_IDS)


def test_packs_scored_matches_expected_files(coverage):
    """Coverage report must quote the actual number of expected.json files
    it inspected — no double-counting, no skipping."""
    assert coverage["packs_scored"] == len(PACK_IDS)


def test_industries_simulated_is_nonempty(coverage):
    """If the lab claims certification, at least one industry was simulated.
    Empty list = the certificate is empty theater."""
    assert coverage["industry_count"] >= 1
    assert len(coverage["industries_simulated"]) == coverage["industry_count"]


def test_seeded_and_custom_coverage_percent_is_honest(coverage):
    """Coverage percentages must be ≤ 100 and grounded in the catalog size.
    The honesty contract: never claim more coverage than the catalog supports."""
    assert 0 <= coverage["seeded_prefix_coverage_pct"] <= 100
    assert 0 <= coverage["custom_prefix_coverage_pct"] <= 100
    # Honest: hit count must be ≤ catalog count
    assert len(coverage["seeded_prefixes_hit"]) <= coverage["seeded_prefixes_in_catalog"]
    assert len(coverage["custom_prefixes_hit"]) <= coverage["custom_prefixes_in_catalog"]


def test_dialect_traps_and_lint_patterns_counted(coverage):
    """The coverage block must surface dialect trap + lint pattern counts so
    reviewers can see the Oracle-dialect surface area."""
    assert coverage["dialect_traps_exercised"] >= 9       # Kimi v1.0 baseline
    assert coverage["oracle_only_lint_patterns"] >= 25    # v1.0 + v1.1 = 17 + 10 minus removed


def test_negative_controls_present_in_coverage(coverage):
    """The three required negative controls must be visible to certificate
    readers via the coverage block."""
    names = set(coverage["negative_controls_present"])
    required = {"seeded_disguised_as_custom", "single_key_fanout", "tenant_secret_leak"}
    missing = required - names
    assert not missing, f"missing negative controls in coverage: {missing}"
    assert coverage["negative_control_count"] == len(names)


def test_permission_scenarios_count_includes_raw_oracle(coverage):
    """Both static SCENARIOS and RAW_ORACLE_SCENARIOS must contribute to the
    permission-coverage figure — raw Oracle scenarios cover the WITH ADMIN
    OPTION parser path Kimi flagged."""
    assert coverage["permission_scenarios"] >= 9
    assert coverage["raw_oracle_permission_scenarios"] >= 5


def test_must_exclude_count_matches_sum_across_packs(coverage):
    """Spot-check: must_exclude must accumulate across all expected files."""
    import json
    total = 0
    for pid in PACK_IDS:
        blob = json.loads((LAB_ROOT / "expected" / f"{pid}.expected.json").read_text())
        total += len(blob.get("must_exclude", []))
    assert coverage["must_exclude_objects"] == total


def test_markdown_renders_industry_list(coverage):
    """Generated markdown must include the actual industry names — not just
    a count — so certificate readers can see what was simulated."""
    md = "\n".join(coverage_to_markdown(coverage))
    for industry in coverage["industries_simulated"]:
        assert industry in md, f"industry {industry!r} missing from markdown"


def test_markdown_includes_negative_control_names(coverage):
    md = "\n".join(coverage_to_markdown(coverage))
    for nc in coverage["negative_controls_present"]:
        assert nc in md, f"negative control {nc!r} missing from markdown"


def test_coverage_warnings_surface_low_seeded_coverage(coverage):
    """ChatGPT 2026-05-18 explicit instruction: do not bury low coverage.
    Below the 50% threshold a visible warning must be produced.

    Today's seeded coverage is ~9% so the warning must fire."""
    from coverage_report import coverage_warnings, COVERAGE_WARNING_THRESHOLD_PCT
    warnings = coverage_warnings(coverage)
    if coverage["seeded_prefix_coverage_pct"] < COVERAGE_WARNING_THRESHOLD_PCT:
        assert warnings, (
            f"low seeded coverage ({coverage['seeded_prefix_coverage_pct']}%) "
            f"produced no warning — the certificate would silently understate the gap"
        )
        # Warning text must include the numeric coverage so reviewers can
        # see how low it is without scrolling to the table.
        assert any(str(coverage['seeded_prefix_coverage_pct']) in w
                   for w in warnings)


def test_coverage_warning_appears_above_table_in_markdown(coverage):
    """The warning must appear ABOVE the coverage table — otherwise a
    reviewer scrolls through 15 rows of green checkmarks before seeing it."""
    from coverage_report import coverage_to_markdown
    md = "\n".join(coverage_to_markdown(coverage))
    if coverage["seeded_prefix_coverage_pct"] < 50:
        warn_idx = md.find("Coverage warning")
        table_idx = md.find("| Dimension | Value |")
        assert warn_idx >= 0, "warning text missing entirely"
        assert table_idx >= 0, "coverage table missing"
        assert warn_idx < table_idx, \
            "coverage warning must appear before the coverage table"


def test_coverage_disclaims_what_was_not_tested(coverage):
    """If the seeded-prefix coverage is < 50%, the markdown should make that
    obvious by listing which prefixes WERE hit (not just claiming a passing
    grade). Pins the honesty contract."""
    md = "\n".join(coverage_to_markdown(coverage))
    # The 'Seeded prefixes hit by at least one pack' section must list the
    # specific prefixes, not just 'all of them'
    assert "Seeded prefixes hit by at least one pack" in md
    if coverage["seeded_prefixes_hit"]:
        # Each hit prefix appears in the markdown
        for p in coverage["seeded_prefixes_hit"]:
            assert p in md
