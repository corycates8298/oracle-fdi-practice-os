"""conftest.py — pytest config for the FDI Conformance Harness.

Adds --certify flag:
    python -m pytest harness/ -v --certify

When the flag is set, on a 100% pass session we emit the
FDI-CONFORMANCE CERTIFIED label + write a signed certificate.
"""

from __future__ import annotations

import datetime
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def pytest_addoption(parser):
    parser.addoption(
        "--certify",
        action="store_true",
        default=False,
        help="Emit FDI-CONFORMANCE certification label after the suite passes.",
    )


@pytest.fixture(scope="session")
def certify_flag(request):
    return request.config.getoption("--certify")


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    """Emit the certification label after the suite finishes."""
    if not config.getoption("--certify"):
        return
    failed = terminalreporter.stats.get("failed", [])
    passed = terminalreporter.stats.get("passed", [])
    if failed:
        terminalreporter.write_sep("=", "FDI-CONFORMANCE FAILED v1.0.0", red=True, bold=True)
        terminalreporter.write_line(
            f"  {len(failed)} test(s) failed; {len(passed)} passed."
        )
        return

    # 100% pass — issue certificate
    from harness.certify import FDIConformanceCertification
    cert = FDIConformanceCertification(tool_version="1.0.0")
    report = cert.run_suite()
    if not report.all_passed:
        terminalreporter.write_sep("=", "FDI-CONFORMANCE FAILED v1.0.0 (orchestrator)",
                                    red=True, bold=True)
        return

    terminalreporter.write_sep("=", report.label(), green=True, bold=True)
    out_dir = Path(__file__).resolve().parent / "certificates"
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    cert_md = out_dir / f"pytest_certificate_{ts}.md"
    cert_json = out_dir / f"pytest_certificate_{ts}.json"
    cert_md.write_text(report.to_markdown())
    cert_json.write_text(report.to_json())
    terminalreporter.write_line(f"  Certificate: {cert_md}")
    terminalreporter.write_line(f"  JSON:        {cert_json}")
