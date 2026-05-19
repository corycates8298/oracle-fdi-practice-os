"""Tests for harness/certify.py — orchestrator end-to-end."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.certify import (
    FDIConformanceCertification, CertificationReport,
    _run_schema_tests, _run_permission_tests, _run_dialect_tests,
    _run_env_tests, _run_auth_tests, _run_perf_tests,
)


def test_schema_suite_passes():
    r = _run_schema_tests()
    assert r.passed, f"schema suite failed: {r.failures}"


def test_permission_suite_passes():
    r = _run_permission_tests()
    assert r.passed, f"permission suite failed: {r.failures}"


def test_dialect_suite_passes():
    r = _run_dialect_tests()
    assert r.passed, f"dialect suite failed: {r.failures}"


def test_env_suite_passes():
    r = _run_env_tests()
    assert r.passed, f"env suite failed: {r.failures}"


def test_auth_suite_passes():
    r = _run_auth_tests()
    assert r.passed, f"auth suite failed: {r.failures}"


def test_perf_suite_passes():
    r = _run_perf_tests()
    assert r.passed, f"perf suite failed: {r.failures}"


def test_full_certification_passes():
    """End-to-end: every suite, every assertion, every hostile input."""
    cert = FDIConformanceCertification(tool_version="1.1.0")
    report = cert.run_suite()
    assert report.all_passed, (
        f"certification FAILED — suites: "
        f"{[(r.suite, r.passed, r.failures) for r in report.results if not r.passed]}"
    )
    assert "CERTIFIED" in report.label()


def test_report_to_json_parseable():
    cert = FDIConformanceCertification(tool_version="1.1.0")
    report = cert.run_suite()
    import json
    data = json.loads(report.to_json())
    assert "label" in data
    assert "results" in data
    # 6 original + behavioral_diff + oac_concierge_static + negative_controls
    # (negative_controls is intentionally last — Kimi 2026-05-18 ordering rule)
    assert len(data["results"]) == 9
    assert data["results"][-1]["suite"] == "negative_controls", \
        "negative_controls must be the last suite in the report"


def test_warning_buckets_are_separated():
    """ChatGPT 2026-05-18: manual-review warnings and Oracle/DuckDB behavioral
    warnings are different kinds of warning. Bucket them in the report API."""
    cert = FDIConformanceCertification(tool_version="1.1.0")
    report = cert.run_suite()
    # The sum of the buckets must equal total_warnings — no double-counting
    # and no warnings escape the taxonomy.
    bucket_sum = (report.manual_review_warnings + report.behavioral_warnings
                   + report.oracle_required_validations)
    assert bucket_sum == report.total_warnings, (
        f"warnings escape the bucket taxonomy: total={report.total_warnings}, "
        f"buckets sum to {bucket_sum}"
    )
    # Today: 1 manual-review (empty_string_is_null in dialect_fidelity)
    # and N behavioral (one per BEHAVIORAL_DIFFS entry). Pin the relative
    # ordering so a regression that empties either bucket fires.
    assert report.manual_review_warnings >= 1
    assert report.behavioral_warnings >= 1
    assert report.oracle_required_validations == 0   # none today
    assert report.blockers == 0


def test_label_splits_warning_buckets_when_both_present():
    """The runtime label must distinguish manual-review from behavioral
    warnings — 'WITH 12 MANUAL-REVIEW WARNINGS' lumped both, which made the
    classifier look like it had 12 unresolved decisions."""
    cert = FDIConformanceCertification(tool_version="1.1.0")
    report = cert.run_suite()
    label = report.label()
    if report.manual_review_warnings > 0 and report.behavioral_warnings > 0:
        assert "MANUAL-REVIEW" in label
        assert "BEHAVIORAL" in label


def test_negative_controls_is_last_suite():
    """ChatGPT 2026-05-18 ordering rule: the suite a reviewer looks at last
    must be the one that proves the harness catches its own blind spots."""
    cert = FDIConformanceCertification(tool_version="1.1.0")
    report = cert.run_suite()
    assert report.results[-1].suite == "negative_controls"


def test_report_to_markdown_includes_label():
    cert = FDIConformanceCertification(tool_version="1.1.0")
    report = cert.run_suite()
    md = report.to_markdown()
    assert report.label() in md
