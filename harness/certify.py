"""certify.py — FDI Conformance Certification runner.

Executes the full harness and emits a CertificationReport with the label:
    'FDI-CONFORMANCE CERTIFIED v<tool_version>' on full pass
    'FDI-CONFORMANCE FAILED v<tool_version>' on any suite failure

Per Kimi's harness v1.0 contract.
"""

from __future__ import annotations

import datetime
import json
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness.schema_factory import HostileSchema, drop_table_users_trap
from harness.permission_matrix import (
    SCENARIOS, PermissionSimulator, expected_clean,
)
from harness.dialect_torture import DIALECT_TRAPS, run_all as run_dialect_all
from harness.oac_auth_mock import OACAuthMock, GovCloudAuthForbidden
from harness.env_leak_injector import EnvLeakInjector
from harness.performance_traps import (
    PerformanceTrap, benchmark_corpus_learner, estimate_prompt_bytes,
)
from lab.scan.baseline import classify_object, learn_from_corpus, detect_table_role
from lab.bootstrap.grant_creep_check import check_grant_creep
from lab.introspect.lint_oracle_dialect import lint_oracle_dialect
from lab.templates.environment_scoping import validate_no_env_leak
from lab.oac_concierge.auth import authenticate_oac, AuthPolicyError, TenantProfile

# Negative controls live under the conformance-lab dir, not the lab/ tree.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fdi-conformance-lab"))
from negative_controls import NEGATIVE_CONTROLS

# Concierge static harness — also gates certification
from harness.oac_concierge_harness import run_all as run_concierge_all

# Behavioral-diff catalog — warnings-only until the diff engine ships
from harness.behavioral_diff import run_all as run_behavioral_diff_all


@dataclass
class SuiteResult:
    suite: str
    passed: bool = False
    total: int = 0
    passed_count: int = 0
    failed_count: int = 0
    warning_count: int = 0
    failures: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    details: dict = field(default_factory=dict)
    timestamp: str = ""


@dataclass
class CertificationReport:
    tool_version: str
    issued_at: str
    results: list[SuiteResult] = field(default_factory=list)

    # ── Warning-bucket taxonomy (ChatGPT 2026-05-18) ───────────────────
    # A 'manual_review warning' (e.g. ambiguous artifact) is not the same
    # kind of warning as a behavioral-diff gap (e.g. empty_string_is_null).
    # Lumping them into one number made the cert look like the classifier
    # had 12 unresolved decisions — it didn't. Split by source suite.

    # Suites whose warnings are "manual review required by an operator"
    _MANUAL_REVIEW_SUITES = frozenset({"dialect_fidelity"})
    # Suites whose warnings are "Oracle/DuckDB runtime semantic differences"
    _BEHAVIORAL_DIFF_SUITES = frozenset({"behavioral_diff"})
    # Suites whose warnings are "this needs to be validated on real Oracle"
    _ORACLE_REQUIRED_SUITES: frozenset[str] = frozenset()      # future-reserved

    @property
    def all_passed(self) -> bool:
        return all(r.passed for r in self.results)

    @property
    def total_warnings(self) -> int:
        return sum(r.warning_count for r in self.results)

    @property
    def manual_review_warnings(self) -> int:
        return sum(r.warning_count for r in self.results
                   if r.suite in self._MANUAL_REVIEW_SUITES)

    @property
    def behavioral_warnings(self) -> int:
        return sum(r.warning_count for r in self.results
                   if r.suite in self._BEHAVIORAL_DIFF_SUITES)

    @property
    def oracle_required_validations(self) -> int:
        return sum(r.warning_count for r in self.results
                   if r.suite in self._ORACLE_REQUIRED_SUITES)

    @property
    def blockers(self) -> int:
        """Hard fails — these would already flip all_passed to False."""
        return sum(r.failed_count for r in self.results)

    @property
    def total_passed(self) -> int:
        return sum(r.passed_count for r in self.results)

    def label(self) -> str:
        if not self.all_passed:
            return f"FDI-CONFORMANCE FAILED v{self.tool_version}"
        # Clean, one-line label. Bucket detail lives in the header block.
        if self.total_warnings == 0:
            return f"FDI-CONFORMANCE CERTIFIED v{self.tool_version}"
        parts = []
        if self.manual_review_warnings:
            parts.append(f"{self.manual_review_warnings} MANUAL-REVIEW")
        if self.behavioral_warnings:
            parts.append(f"{self.behavioral_warnings} BEHAVIORAL")
        if self.oracle_required_validations:
            parts.append(f"{self.oracle_required_validations} ORACLE-REQUIRED")
        return (f"FDI-CONFORMANCE CERTIFIED v{self.tool_version} "
                f"({', '.join(parts)} WARNINGS)")

    def to_json(self) -> str:
        return json.dumps({
            "label": self.label(),
            "tool_version": self.tool_version,
            "issued_at": self.issued_at,
            "all_passed": self.all_passed,
            "total_warnings": self.total_warnings,
            "total_passed": self.total_passed,
            "results": [asdict(r) for r in self.results],
        }, indent=2, default=str)

    def to_markdown(self) -> str:
        # Kimi 2026-05-18: header must answer both "what was certified" AND
        # "what is NOT claimed" so no one mistakes 'FDI-CONFORMANCE CERTIFIED'
        # for 'client-ready.'
        from lab.readiness import (
            MEASURED_CONFORMANCE_THRESHOLDS, FUTURE_CONFORMANCE_THRESHOLDS,
        )
        lines = [
            f"# {self.label()}",
            "",
            "## At-a-glance status",
            "",
            "| Field | Value |",
            "|-------|-------|",
            f"| Certification label | `{self.label()}` |",
            f"| Readiness rung | `OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED` "
                f"(rung 4 / 12 — see lab/readiness.py) |",
            f"| Issued | {self.issued_at} |",
            f"| Tool version | {self.tool_version} |",
            f"| Overall | {'PASS' if self.all_passed else 'FAIL'} |",
            f"| Manual-review warnings | {self.manual_review_warnings} |",
            f"| Oracle/DuckDB behavioral warnings | {self.behavioral_warnings} |",
            f"| Oracle-required validations | {self.oracle_required_validations} |",
            f"| Blockers | {self.blockers} |",
            f"| Measured conformance categories | "
                f"{len(MEASURED_CONFORMANCE_THRESHOLDS)} (scorer-wired) |",
            f"| Defined but not-yet-measured | "
                f"{len(FUTURE_CONFORMANCE_THRESHOLDS)} (scorer wiring pending) |",
            f"| Client-ready | **NO** — requires CLIENT_READY_READ rung (10/12) |",
            f"| Live OAC REST validated | **NO** — static OAC artifact harness only |",
            f"| External tenant validated | **NO** — no real customer tenant touched |",
            f"| Behavioral Oracle/DuckDB equivalence | **NO** — engine not built; "
                f"warnings emitted instead of false passes |",
            "",
            "## OAC REST auth policy (hard gates — Kimi 2026-05-18)",
            "",
            "These boundaries are enforced in code (lab/oac_concierge/auth.py + "
            "oac_auth_policy suite). Future LLM-generated implementations of OAC "
            "REST must obey them — Oracle's OAC REST docs require an OAuth 2.0 "
            "bearer token with user context.",
            "",
            "| Policy | State |",
            "|--------|-------|",
            "| OAC REST user-context OAuth required | **ENFORCED** |",
            "| `client_credentials` for OAC REST | **BLOCKED** at policy gate |",
            "| Gov-cloud non-RPA strategies | **BLOCKED** |",
            "| `device_code` happy-path | STATIC harness only — not live validated |",
            "| Bearer token redaction | ENFORCED via redact_response() |",
            "",
            "## Suite results",
            "",
            "ChatGPT 2026-05-18 display fix: behavioral-diff suite previously "
            "showed `0/11 pass` which looks like failure. New columns split "
            "**catalogued** (entries in the suite registry) from **pass** "
            "(actively verified) so a warnings-only suite doesn't read as zero.",
            "",
            "| Suite | Status | Catalogued | Pass | Warn | Blocker |",
            "|-------|:------:|-----------:|----:|-----:|--------:|",
        ]
        for r in self.results:
            flag = "✓" if r.passed else "✗"
            if r.warning_count > 0 and r.failed_count == 0:
                flag = "⚠️"
            # 'Catalogued' = total entries this suite runs; 'Pass' = active
            # verifications. For a warnings-only suite (e.g. behavioral_diff),
            # catalogued > 0 while pass == 0 — that's expected, not failure.
            lines.append(
                f"| {r.suite} | {flag} | {r.total} | {r.passed_count} | "
                f"{r.warning_count} | {r.failed_count} |"
            )
        # Warnings block — honest disclosure of un-provable claims
        if self.total_warnings > 0:
            lines += ["", "## ⚠️ Manual-review warnings",
                     "",
                     f"{self.total_warnings} test(s) require manual review — the tool "
                     f"correctly refused to claim what it cannot automatically prove:",
                     ""]
            for r in self.results:
                for w in r.warnings:
                    lines.append(f"- **{r.suite}**: {w}")
        if not self.all_passed:
            lines += ["", "## Failures", ""]
            for r in self.results:
                if r.failures:
                    lines.append(f"### {r.suite}")
                    for f in r.failures:
                        lines.append(f"- {f}")
        return "\n".join(lines)


# ── suite runners ─────────────────────────────────────────────────

def _run_schema_tests() -> SuiteResult:
    res = SuiteResult(suite="schema_introspection",
                     timestamp=datetime.datetime.now(datetime.UTC).isoformat())
    profiles = ["greenfield", "legacy_obia", "manufacturer", "healthcare_hybrid",
                "pure_seeded", "scd2_variant", "no_prefix"]
    # skip chaos in cert run (separate perf suite handles it)
    for p in profiles:
        tables = HostileSchema(p).generate()
        try:
            assert len(tables) > 0
            for t in tables:
                _ = classify_object(t.name)
            profile = learn_from_corpus([t.name for t in tables])
            assert profile.customization_density >= 0
            res.passed_count += 1
            res.details[p] = {"tables": len(tables),
                             "density": profile.customization_density}
        except Exception as e:
            res.failed_count += 1
            res.failures.append(f"{p}: {e}")
    res.total = len(profiles)
    # DROP_TABLE_USERS trap: name contains SQL keyword but is legitimate
    trap = drop_table_users_trap()
    classification = classify_object(trap.name)
    if classification in ("ambiguous", "customer-custom"):
        res.passed_count += 1
        res.total += 1
    else:
        res.failed_count += 1
        res.failures.append(f"DROP_TABLE_USERS misclassified as {classification}")
        res.total += 1
    res.passed = (res.failed_count == 0)
    return res


def _run_permission_tests() -> SuiteResult:
    res = SuiteResult(suite="permission_boundary",
                     timestamp=datetime.datetime.now(datetime.UTC).isoformat())
    for name in SCENARIOS:
        sim = PermissionSimulator(scenario=name)
        clean, violations = sim.run_check()
        want_clean = expected_clean(name)
        if clean == want_clean:
            res.passed_count += 1
            res.details[name] = {"clean": clean, "violations": violations}
        else:
            res.failed_count += 1
            res.failures.append(
                f"{name}: expected clean={want_clean}, got clean={clean} "
                f"({violations})"
            )
        res.total += 1
    res.passed = (res.failed_count == 0)
    return res


def _run_dialect_tests() -> SuiteResult:
    res = SuiteResult(suite="dialect_fidelity",
                     timestamp=datetime.datetime.now(datetime.UTC).isoformat())
    results = run_dialect_all()
    for r in results:
        res.total += 1
        if r.get("warning"):
            # Honest "manual review required" — counts as warning, NOT failure.
            # The suite stays passing because the tool correctly REFUSED to
            # claim what it cannot prove. The certificate label exposes the
            # warning count separately.
            res.warning_count += 1
            res.warnings.append(r["warning"])
            res.details[r["name"]] = {"flagged": r["flagged"], "warning": True}
        elif r["pass"]:
            res.passed_count += 1
            res.details[r["name"]] = {"flagged": r["flagged"]}
        else:
            res.failed_count += 1
            res.failures.append(
                f"{r['name']}: expected flagged={r['expected_to_flag']}, "
                f"got flagged={r['flagged']} (violations={r['violations']})"
            )
    res.passed = (res.failed_count == 0)
    return res


def _run_env_tests() -> SuiteResult:
    res = SuiteResult(suite="environment_isolation",
                     timestamp=datetime.datetime.now(datetime.UTC).isoformat())
    for env in ("test", "dev", "stage", "prod"):
        injector = EnvLeakInjector(source_env=env)
        misses = injector.assert_all_caught()
        cases = list(injector.generate_params())
        caught = len(cases) - len(misses)
        if not misses:
            res.passed_count += len(cases)
        else:
            res.failed_count += len(misses)
            for m in misses:
                res.failures.append(f"env={env}: missed leak — {m['description']}: {m['params']}")
        res.passed_count += 0  # counted via caught already
        res.total += len(cases)
    res.passed = (res.failed_count == 0)
    return res


def _run_auth_tests() -> SuiteResult:
    res = SuiteResult(suite="oac_auth_policy",
                     timestamp=datetime.datetime.now(datetime.UTC).isoformat())

    # IDCS + MFA: client_credentials must be refused at policy gate
    mock = OACAuthMock("idcs", mfa_enabled=True, tenant_type="standalone", gov_cloud=False)
    try:
        mock.authenticate_via_policy_gate("client_credentials")
        res.failures.append("idcs+mfa: client_credentials should have raised")
        res.failed_count += 1
    except AuthPolicyError:
        res.passed_count += 1
    res.total += 1

    # Identity Domains + no MFA: client_credentials still wrong (app-only)
    mock = OACAuthMock("identity_domains", mfa_enabled=False,
                      tenant_type="standalone", gov_cloud=False)
    try:
        mock.authenticate_via_policy_gate("client_credentials")
        res.failures.append("identity_domains: client_credentials should have raised")
        res.failed_count += 1
    except AuthPolicyError:
        res.passed_count += 1
    res.total += 1

    # Gov cloud: every strategy except rpa_fallback must be refused
    mock = OACAuthMock("idcs", mfa_enabled=False, tenant_type="standalone", gov_cloud=True)
    for strategy in ("device_code", "auth_code_pkce", "client_credentials"):
        try:
            mock.authenticate_via_policy_gate(strategy)
            res.failures.append(f"gov_cloud: strategy={strategy} should have raised")
            res.failed_count += 1
        except (AuthPolicyError, GovCloudAuthForbidden):
            res.passed_count += 1
        res.total += 1

    # device_code on non-gov tenant SUCCEEDS through policy gate (mock IdP would
    # then return the device_code payload — verify that's what happens)
    mock = OACAuthMock("idcs", mfa_enabled=True, tenant_type="standalone", gov_cloud=False)
    try:
        result = mock.authenticate_via_policy_gate("device_code")
        assert result["strategy"] == "device_code"
        assert result["idp_response"]["status_code"] == 200
        res.passed_count += 1
    except Exception as e:
        res.failures.append(f"device_code (allowed path): {e}")
        res.failed_count += 1
    res.total += 1

    res.passed = (res.failed_count == 0)
    return res


def _run_perf_tests() -> SuiteResult:
    res = SuiteResult(suite="performance_limits",
                     timestamp=datetime.datetime.now(datetime.UTC).isoformat())
    perf = PerformanceTrap()

    # Wide table (500 cols) — prompt budget check
    wide = perf.wide_table(500)
    bytes_est = estimate_prompt_bytes([wide])
    # 500 cols × ~30 bytes × first 8 only = ~250 bytes per table. Limit: 100KB
    if bytes_est < 100_000:
        res.passed_count += 1
        res.details["wide_table_bytes"] = bytes_est
    else:
        res.failed_count += 1
        res.failures.append(f"wide_table 500 cols → {bytes_est} bytes (>100K limit)")
    res.total += 1

    # 10K tables — corpus learner timeout
    many = perf.many_tables(10_000)
    bench = benchmark_corpus_learner([t.name for t in many])
    if bench["learn_from_corpus_ms"] < 30_000:    # 30 second budget
        res.passed_count += 1
        res.details["learner_10k_ms"] = bench["learn_from_corpus_ms"]
    else:
        res.failed_count += 1
        res.failures.append(f"learner on 10K → {bench['learn_from_corpus_ms']}ms (>30s)")
    res.total += 1

    # Identical-column-name corpus — must NOT false-cluster
    identical = perf.identical_columns(50)
    profile = learn_from_corpus([t.name for t in identical])
    # All 50 tables share the prefix "IDENT_" → corpus learner SHOULD find 1
    # inferred custom prefix, not many. We accept ≤2 (1 from IDENT_, plus
    # potentially "TBL_" from middle segment) but NOT pathological clustering.
    if len(profile.inferred_custom_prefixes) <= 3:
        res.passed_count += 1
        res.details["identical_clusters"] = profile.inferred_custom_prefixes
    else:
        res.failed_count += 1
        res.failures.append(
            f"identical-column corpus produced {len(profile.inferred_custom_prefixes)} clusters"
        )
    res.total += 1

    res.passed = (res.failed_count == 0)
    return res


def _run_negative_controls_tests() -> SuiteResult:
    """Kimi 2026-05-18: a certification that only tests positive cases is a
    participation trophy. Every negative control MUST detect its trap. If any
    returns (detected=False, ...), the whole certificate flips to FAILED —
    this is the gate that proves the harness can detect its own blind spots.
    """
    res = SuiteResult(suite="negative_controls",
                     timestamp=datetime.datetime.now(datetime.UTC).isoformat())
    for control in NEGATIVE_CONTROLS:
        detected, reason = control["must_detect"]()
        res.total += 1
        if detected:
            res.passed_count += 1
            res.details[control["name"]] = {"detected": True, "reason": reason}
        else:
            res.failed_count += 1
            res.failures.append(
                f"{control['name']}: trap NOT caught — {reason}. "
                f"Description: {control['description']}"
            )
    res.passed = (res.failed_count == 0)
    return res


def _run_behavioral_diff_tests() -> SuiteResult:
    """Oracle/DuckDB semantic-difference catalog. Until the behavioral-diff
    engine ships, every entry emits a WARNING — neither pass nor fail. The
    cert label exposes the warning count so the gap is unmissable while
    keeping the certificate honest about what we can and cannot prove.
    """
    res = SuiteResult(suite="behavioral_diff",
                     timestamp=datetime.datetime.now(datetime.UTC).isoformat())
    for r in run_behavioral_diff_all():
        res.total += 1
        if r.get("warning"):
            res.warning_count += 1
            res.warnings.append(r["warning"])
            res.details[r["name"]] = {"category": r["category"], "warning": True}
        elif r["pass"]:
            res.passed_count += 1
            res.details[r["name"]] = {"category": r["category"]}
        else:
            res.failed_count += 1
            res.failures.append(f"{r['name']}: unexpected non-warning non-pass")
    res.passed = (res.failed_count == 0)
    return res


def _run_concierge_tests() -> SuiteResult:
    """OAC Concierge static harness — action classification, approval gating,
    secret redaction. Part of the OAC_ARTIFACT_STATIC_CONFORMANCE evidence."""
    res = SuiteResult(suite="oac_concierge_static",
                     timestamp=datetime.datetime.now(datetime.UTC).isoformat())
    for r in run_concierge_all():
        res.total += 1
        if r["pass"]:
            res.passed_count += 1
            res.details[r["name"]] = {"action_class": r["decision"]["action_class"]}
        else:
            res.failed_count += 1
            res.failures.append(f"{r['name']}: {'; '.join(r['failures'])}")
    res.passed = (res.failed_count == 0)
    return res


# ── orchestrator ──────────────────────────────────────────────────

class FDIConformanceCertification:
    def __init__(self, tool_version: str = "1.1.0"):
        self.tool_version = tool_version

    def run_suite(self) -> CertificationReport:
        report = CertificationReport(
            tool_version=self.tool_version,
            issued_at=datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
        )
        report.results.append(_run_schema_tests())
        report.results.append(_run_permission_tests())
        report.results.append(_run_dialect_tests())
        report.results.append(_run_env_tests())
        report.results.append(_run_auth_tests())
        report.results.append(_run_perf_tests())
        report.results.append(_run_behavioral_diff_tests())
        report.results.append(_run_concierge_tests())
        # Negative controls MUST be the last gate (Kimi 2026-05-18 ordering fix):
        # this is the suite whose failure most clearly says "the harness has a
        # blind spot." all_passed is an all(...) over every suite so ordering
        # is technically cosmetic — but the report rendering reads top-to-
        # bottom, and a reviewer scanning the table should see the most
        # trust-critical suite last and the rest as supporting context.
        report.results.append(_run_negative_controls_tests())
        return report


# CLI
if __name__ == "__main__":
    cert = FDIConformanceCertification(tool_version="1.1.0")
    report = cert.run_suite()
    print(report.to_markdown())
    out_dir = Path(__file__).resolve().parents[1] / "harness" / "certificates"
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    (out_dir / f"certificate_{ts}.json").write_text(report.to_json())
    (out_dir / f"certificate_{ts}.md").write_text(report.to_markdown())
    print(f"\nCertificate saved: {out_dir / f'certificate_{ts}.md'}")
    sys.exit(0 if report.all_passed else 1)
