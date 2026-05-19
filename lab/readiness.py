"""readiness.py — Readiness Label enforcement (Vol 3 / ChatGPT FDI Conformance Lab ladder).

Per the Vol 3 evolution: replace the old SIM_ONLY → TENANT_* → CLIENT_READY_*
ladder with one that distinguishes Oracle-fixture proof from FDI-conformance
proof from external-tenant proof. Losing Tenant Bravo/Tenant Alpha access does NOT block
the tool's promotion path — it just routes through the hostile conformance
lab instead of pretending to validate against a tenant we can't reach.

Promotion ladder (Vol 3 + ChatGPT 2026-05-18 update):
  CORPUS_CLASSIFIED                          — scanner+classifier run, no template
  TEMPLATE_DRAFTED                           — template files on disk, not applied
  ORACLE_FIXTURE_WRITE_STAGED                — deploy+rollback proven on Oracle Free 23ai
  FDI_CONFORMANCE_CERTIFIED                  — hostile multi-tenant conformance lab passed
  OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED  — STATIC OAC artifact harness (semantic/.smml/
                                               workbook/aug) passed. NB: "static" — no live
                                               OAC API has been called. Renamed per ChatGPT
                                               2026-05-18 so the label cannot be misread as
                                               proof of live-tenant integration.
  OAC_AUTH_FLOW_VALIDATED                    — full OAuth flow (device_code or auth_code+PKCE)
                                               proven against a real IdP — IDCS or Identity
                                               Domains. NOT just OACAuthMock policy gate.
  OAC_LIVE_API_READ_VALIDATED                — live OAC REST read calls succeed (list catalog,
                                               fetch model metadata, list workbooks). No writes.
  OAC_LIVE_IMPORT_VALIDATED                  — live import succeeded against a real OAC tenant
                                               with audit-logged before/after artifact diff.
  OAC_LIVE_ROLLBACK_VALIDATED                — live import + rollback both succeeded with
                                               artifact returned to pre-import state, verified
                                               by hash + diff.
  EXTERNAL_TENANT_VALIDATED                  — read-only scan against a real customer FDI tenant
  CLIENT_READY_READ                          — controlled read-only deploy on a real client
  CLIENT_READY_WRITE                         — controlled write + rollback + dual approval

Legacy aliases retained so existing manifests don't break:
  SIM_ONLY                            → CORPUS_CLASSIFIED
  TENANT_READ_VALIDATED               → ORACLE_FIXTURE_WRITE_STAGED (when sourced from Oracle Free)
  TENANT_WRITE_STAGED                 → ORACLE_FIXTURE_WRITE_STAGED
  OAC_ARTIFACT_CONFORMANCE_CERTIFIED  → OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED (pre-rename name)

Rule: every promotion is single-rung. Demotion always allowed (failure rolls back).
"""

from __future__ import annotations

from enum import IntEnum


class ReadinessLabel(IntEnum):
    """Ordered enum — higher value = more validated.

    Rungs 0-4 = static / simulator proof. Rungs 5-8 = LIVE OAC integration
    proof. Rungs 9-11 = client-tenant proof. The static→live split was
    introduced per ChatGPT 2026-05-18: the prior label name conflated 'we
    proved the static harness handles OAC artifacts' with 'we deployed to
    a real OAC tenant'. New names make that distinction unfakeable.
    """
    CORPUS_CLASSIFIED = 0
    TEMPLATE_DRAFTED = 1
    ORACLE_FIXTURE_WRITE_STAGED = 2
    FDI_CONFORMANCE_CERTIFIED = 3
    OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED = 4
    OAC_AUTH_FLOW_VALIDATED = 5
    OAC_LIVE_API_READ_VALIDATED = 6
    OAC_LIVE_IMPORT_VALIDATED = 7
    OAC_LIVE_ROLLBACK_VALIDATED = 8
    EXTERNAL_TENANT_VALIDATED = 9
    CLIENT_READY_READ = 10
    CLIENT_READY_WRITE = 11
    # Legacy aliases — kept so old manifests + certificate JSON parse.
    SIM_ONLY = 0                                # ← legacy alias for CORPUS_CLASSIFIED
    TENANT_READ_VALIDATED = 2                   # ← legacy alias for ORACLE_FIXTURE_WRITE_STAGED
    TENANT_WRITE_STAGED = 2                     # ← legacy alias for ORACLE_FIXTURE_WRITE_STAGED
    OAC_ARTIFACT_CONFORMANCE_CERTIFIED = 4      # ← pre-2026-05-18 name of rung 4

    @classmethod
    def from_str(cls, s: str) -> "ReadinessLabel":
        s = s.strip().upper().replace("-", "_")
        try:
            return cls[s]
        except KeyError:
            raise ValueError(f"unknown readiness label: {s!r}. "
                             f"Allowed: {[m.name for m in cls]}")

    def __str__(self) -> str:
        return self.name


# Canonical promotion sequence (no legacy aliases — those map but aren't in
# the sequence to prevent skipping rungs via alias names).
READINESS_ORDER = [
    ReadinessLabel.CORPUS_CLASSIFIED,
    ReadinessLabel.TEMPLATE_DRAFTED,
    ReadinessLabel.ORACLE_FIXTURE_WRITE_STAGED,
    ReadinessLabel.FDI_CONFORMANCE_CERTIFIED,
    ReadinessLabel.OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED,
    ReadinessLabel.OAC_AUTH_FLOW_VALIDATED,
    ReadinessLabel.OAC_LIVE_API_READ_VALIDATED,
    ReadinessLabel.OAC_LIVE_IMPORT_VALIDATED,
    ReadinessLabel.OAC_LIVE_ROLLBACK_VALIDATED,
    ReadinessLabel.EXTERNAL_TENANT_VALIDATED,
    ReadinessLabel.CLIENT_READY_READ,
    ReadinessLabel.CLIENT_READY_WRITE,
]


def is_client_ready(label: ReadinessLabel | str) -> bool:
    if isinstance(label, str):
        label = ReadinessLabel.from_str(label)
    return label >= ReadinessLabel.CLIENT_READY_READ


def can_promote(current: ReadinessLabel | str, target: ReadinessLabel | str) -> tuple[bool, str]:
    """Returns (allowed, reason). Each promotion is one rung at a time on the
    canonical sequence (legacy aliases collapse to their canonical equivalent
    before the diff is computed)."""
    if isinstance(current, str):
        current = ReadinessLabel.from_str(current)
    if isinstance(target, str):
        target = ReadinessLabel.from_str(target)
    diff = target - current
    if diff == 1:
        return True, "single-rung promotion allowed"
    if diff == 0:
        return False, "already at target label"
    if diff < 0:
        return True, "demotion always allowed (failure rolls back)"
    return False, f"cannot skip rungs ({current} → {target} is +{diff})"


# Evidence gates per readiness level — what artifacts must exist to claim it.
# Used by the conformance lab runner to verify a label is justified by evidence.
EVIDENCE_GATES: dict[str, list[str]] = {
    "CORPUS_CLASSIFIED": [
        "scan_report_json",
        "classifier_output_json",
    ],
    "TEMPLATE_DRAFTED": [
        "manifest_yaml_on_disk",
        "physical_ddl_files_on_disk",
    ],
    "ORACLE_FIXTURE_WRITE_STAGED": [
        "successful_deploy_report_on_oracle_free",
        "forced_failure_rollback_proof",
    ],
    "FDI_CONFORMANCE_CERTIFIED": [
        "seeded_catalog_test_passed",
        "legacy_obia_test_passed",
        "hierarchy_hell_test_passed",
        "parameter_leak_test_passed",
        "grant_rbac_test_passed",
        "mutation_test_passed",
        "rollback_test_passed",
    ],
    "OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED": [
        "semantic_model_diff_proven_against_fixtures",
        "workbook_dependency_mapping_proven_against_fixtures",
        "augmentation_parameterization_proven_against_fixtures",
        "static_harness_label_disclaims_live_proof",
    ],
    "OAC_AUTH_FLOW_VALIDATED": [
        "real_idp_token_issued",            # IDCS or Identity Domains, not a mock
        "token_introspection_succeeded",
        "audit_log_records_auth_attempt",
    ],
    "OAC_LIVE_API_READ_VALIDATED": [
        "list_catalog_objects_via_rest_succeeded",
        "fetch_workbook_metadata_via_rest_succeeded",
        "no_write_calls_made_during_validation",
    ],
    "OAC_LIVE_IMPORT_VALIDATED": [
        "live_import_succeeded",
        "before_after_artifact_hash_diff_recorded",
        "audit_log_records_import",
    ],
    "OAC_LIVE_ROLLBACK_VALIDATED": [
        "live_import_followed_by_rollback_succeeded",
        "post_rollback_artifact_hash_matches_pre_import",
        "audit_log_records_both_operations",
    ],
    "EXTERNAL_TENANT_VALIDATED": [
        "read_only_scan_against_real_customer_tenant",
    ],
    "CLIENT_READY_READ": [
        "production_read_deploy_signed_off",
    ],
    "CLIENT_READY_WRITE": [
        "controlled_write_validated",
        "dual_control_approval_logged",
        "audit_log_entries_present",
    ],
}


# Per-category required pass rates for FDI_CONFORMANCE_CERTIFIED.
#
# Split (Kimi 2026-05-18): the scorer in fdi-conformance-lab/runners/scorer.py
# actually measures NINE categories. Five additional categories were defined
# aspirationally but have no scorer wiring yet. Keeping all fourteen in one
# constant let a reviewer correctly call the discrepancy: the certificate
# would claim "14 categories" but show "9 measured". Now they're separated so
# the certificate header can publish the honest count.
#
# To add a future category, wire it into scorer.py and move it from
# FUTURE_ → MEASURED_ in this file.

MEASURED_CONFORMANCE_THRESHOLDS: dict[str, float] = {
    "seeded_exclusion": 1.00,                  # 100%
    "legacy_obia_handling": 0.98,              # ≥98%
    "prefix_origin_classification": 0.95,      # ≥95%
    "role_classification": 0.95,
    "grain_inference_safety": 1.00,            # 100% hard-fail safety
    "parameter_leak_detection": 1.00,
    "hierarchy_fanout_detection": 1.00,
    "lifecycle_exclusion": 1.00,
    "manual_review_honesty": 1.00,             # no unsafe auto-approval
}

FUTURE_CONFORMANCE_THRESHOLDS: dict[str, float] = {
    "dependency_graph_correctness": 0.95,   # defined; scorer not yet wired
    "rollback_planning": 1.00,
    "grant_rbac_safety": 1.00,
    "semantic_artifact_mapping": 0.90,
    "mutation_resilience": 0.95,
}

# Back-compat alias. Old code (scorer + certify) loops on this dict; with the
# union it still loops over all 14 keys but only the 9 measured ones receive
# actual scores at runtime. The certificate now exposes the split explicitly
# so a reviewer can count both numbers.
CONFORMANCE_PASS_THRESHOLDS: dict[str, float] = {
    **MEASURED_CONFORMANCE_THRESHOLDS,
    **FUTURE_CONFORMANCE_THRESHOLDS,
}
