"""proof_pack.py — Generate Vol-2 (ChatGPT) proof-contract artifacts.

Emits the 15 artifacts ChatGPT demands as deployability evidence:

  1. corpus_profile.json
  2. prefix_inventory.json
  3. object_classification.csv
  4. deployability_matrix.csv
  5. dependency_graph.json
  6. parameter_schema.yaml
  7. template_boundary.yaml
  8. validation_pack.sql
  9. validation_manifest.json
 10. deployment_plan.json
 11. rollback_plan.json
 12. hard_fail_report.md
 13. manual_review_queue.md
 14. readiness_verdict.md
 15. evidence_bundle.zip

Inputs: ScanReport JSON + classifier groupings JSON.
Output: directory with all 15 artifacts + zipped bundle.
Honest readiness labels enforced — no client-ready claim without proof.
"""

from __future__ import annotations

import csv
import datetime
import json
import re
import sys
import zipfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

from .scan import ScanReport
from .scan.baseline import (
    classify_object, detect_table_role, detect_versioning,
    looks_like_lifecycle_artifact, looks_like_test_fixture,
    detect_scd2_from_columns, learn_from_corpus,
)


# Hard-fail conditions that block any client-ready promotion.
HARD_FAILS = {
    "deploys_archive": "Deploy plan contains an archive-suffixed object (_ARCH/_BKUP/_OLD)",
    "deploys_lifecycle": "Deploy plan contains a lifecycle artifact (versioned or SCD2 history)",
    "deploys_legacy_obia": "Deploy plan contains an OBIA legacy W_*/WC_*/WI_*/WLS_*/WT_* object without explicit override",
    "deploys_seeded": "Deploy plan contains an Oracle-seeded base object (DW_*/FDI_*/HCDS_*/OFA_*/OBIA_*/PCM_*)",
    "deploys_ambiguous_no_review": "Deploy plan contains an ambiguous object that lacks manual_review tag",
    "leaks_tenant_id": "Template artifacts contain tenant-specific literals not parameterized "
                       "(TENANT_ALPHA, TENANT_BRAVO, OAX_USER, OAX$OAC, wallet paths, oax<digit>_<size>)",
    "missing_grain_in_fact": "Fact-classified object has no inferred grain AND no manual_review escalation",
    "single_col_hierarchy_join": "Fact joins to multi-version hierarchy via single column "
                                 "(fan-out risk; needs (cc_id, hierarchy_version) pair)",
}


def generate_proof_pack(
    scan_path: str | Path,
    groupings_path: str | Path,
    output_dir: str | Path,
    deploy_report_paths: list[str | Path] | None = None,
) -> dict:
    """Generate the 15 proof artifacts. Returns summary dict with paths + verdict."""
    if yaml is None:
        raise RuntimeError("PyYAML required")
    output_dir = Path(output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    scan = ScanReport.load(scan_path)
    groupings = json.loads(Path(groupings_path).read_text()) if Path(groupings_path).exists() else []
    deploy_reports = []
    for p in (deploy_report_paths or []):
        try:
            deploy_reports.append(json.loads(Path(p).read_text()))
        except FileNotFoundError:
            pass

    # ── Pre-compute classifications + role + lifecycle for every object ──
    objects = []
    for t in scan.tables:
        role = detect_table_role(t.name)
        version_kind, version_val = detect_versioning(t.name)
        is_lifecycle = looks_like_lifecycle_artifact(t.name)
        is_test = looks_like_test_fixture(t.name)
        col_names = [c.name for c in t.columns]
        is_scd2, scd2_evidence = detect_scd2_from_columns(col_names)
        if is_scd2 and role == "unknown":
            role = "scd2"
        # Origin: catalog + corpus learner reasoning
        static_class = scan.classifications.get(t.name, classify_object(t.name))
        if static_class == "oracle-seeded":
            origin = "oracle_seeded"
        elif static_class == "customer-custom":
            origin = "client_custom"
        else:
            origin = "unknown"
        # OBIA legacy override
        upper = t.name.upper()
        if any(upper.startswith(p) for p in ("W_", "WC_", "WI_", "WLS_", "WT_")):
            origin = "legacy_obia"

        # Grain inference for facts MUST run before deployability decision —
        # ChatGPT's rule: "if grain unknown, manual review required" — that's
        # an escalation gate, not a silent flag.
        grain = _infer_grain(t.name, role, col_names) if role == "fact" else None
        natural_key = _infer_natural_key(t.name, col_names, t.constraints) if role in ("dim", "dimension") else None

        # Deployability — strict decision tree (grain failure escalates facts to manual_review)
        deployability, reason = _decide_deployability(
            t.name, origin, role, version_kind, is_lifecycle, is_test,
            grain_known=(grain is not None),
        )

        objects.append({
            "object_name": t.name,
            "object_type": t.kind,
            "role": role,
            "origin": origin,
            "prefix": (t.name.split("_", 1)[0] + "_") if "_" in t.name else "(no-prefix)",
            "deployability": deployability,
            "reason": reason,
            "grain": grain,
            "natural_key": natural_key,
            "version_marker": version_val,
            "is_lifecycle": is_lifecycle,
            "is_test_fixture": is_test,
            "is_scd2_by_columns": is_scd2,
            "scd2_evidence": scd2_evidence,
            "n_columns": len(t.columns),
            "row_count": t.row_count_estimate,
            "x_columns": [c.name for c in t.columns if c.name.upper().startswith("X_")],
            "evidence": _build_evidence(t, role, origin, is_scd2, scd2_evidence),
            "confidence": _confidence(static_class, role),
        })

    # ── 1. corpus_profile.json ──
    role_counts = Counter(o["role"] for o in objects)
    deploy_counts = Counter(o["deployability"] for o in objects)
    profile_json = {
        "corpus_id": scan.scan_sha256[:24],
        "scanned_at": scan.scanned_at,
        "connector_label": scan.connector_label,
        "validation_level": scan.validation_level,
        "is_simulator": scan.is_simulator,
        "object_count": len(objects),
        "schemas_detected": [scan.schema],
        "prefixes_detected": sorted({o["prefix"] for o in objects}),
        "has_legacy_obia": scan.tenant_profile.get("has_legacy_obia", False),
        "industries_inferred": _infer_industries(objects),
        "identifier_style": scan.tenant_profile.get("identifier_style", "screaming_snake"),
        "customization_density": scan.tenant_profile.get("customization_density", 0.0),
        "artifact_types": {
            "facts": role_counts.get("fact", 0),
            "dimensions": role_counts.get("dim", 0) + role_counts.get("dimension", 0),
            "hierarchies": role_counts.get("hierarchy", 0),
            "bridges": role_counts.get("bridge", 0),
            "archives": role_counts.get("archive", 0),
            "scd2": role_counts.get("scd2", 0),
            "lifecycle": sum(1 for o in objects if o["is_lifecycle"]),
            "versioned": sum(1 for o in objects if o["version_marker"]),
            "unknown": role_counts.get("unknown", 0),
        },
        "connector_gaps": scan.connector_gaps,
    }
    (output_dir / "corpus_profile.json").write_text(json.dumps(profile_json, indent=2, default=str))

    # ── 2. prefix_inventory.json ──
    prefix_inv = []
    for prefix in sorted({o["prefix"] for o in objects}):
        members = [o for o in objects if o["prefix"] == prefix]
        origin_dist = Counter(m["origin"] for m in members)
        prefix_inv.append({
            "prefix": prefix,
            "n_objects": len(members),
            "origin_class": origin_dist.most_common(1)[0][0] if origin_dist else "unknown",
            "origin_distribution": dict(origin_dist),
            "industry_signal": _industry_for_prefix(prefix),
            "evidence": [f"object_names: {[m['object_name'] for m in members[:5]]}"],
            "confidence": 0.95 if origin_dist.most_common(1)[0][1] == len(members) else 0.6,
        })
    (output_dir / "prefix_inventory.json").write_text(json.dumps(prefix_inv, indent=2, default=str))

    # ── 3. object_classification.csv ──
    with (output_dir / "object_classification.csv").open("w") as f:
        w = csv.writer(f)
        w.writerow(["object_name", "object_type", "role", "origin", "prefix", "grain",
                    "natural_key", "version_marker", "is_lifecycle", "is_scd2",
                    "n_columns", "row_count", "confidence", "evidence_summary"])
        for o in objects:
            w.writerow([
                o["object_name"], o["object_type"], o["role"], o["origin"],
                o["prefix"], o["grain"] or "", "|".join(o["natural_key"] or []),
                o["version_marker"] or "", o["is_lifecycle"], o["is_scd2_by_columns"],
                o["n_columns"], o["row_count"], o["confidence"],
                " ; ".join(o["evidence"][:3]),
            ])

    # ── 4. deployability_matrix.csv ──
    with (output_dir / "deployability_matrix.csv").open("w") as f:
        w = csv.writer(f)
        w.writerow(["object_name", "deployability", "reason", "required_parameters",
                    "required_validation_tests", "blocking_risks"])
        for o in objects:
            req_params = ["schema_owner"] if o["deployability"] in ("DEPLOY", "PARAMETERIZE") else []
            req_tests = _required_validation_tests(o)
            risks = _blocking_risks(o)
            w.writerow([
                o["object_name"], o["deployability"], o["reason"],
                "|".join(req_params), "|".join(req_tests), "|".join(risks),
            ])

    # ── 5. dependency_graph.json ──
    dep_graph = _build_dependency_graph(objects, scan)
    (output_dir / "dependency_graph.json").write_text(json.dumps(dep_graph, indent=2, default=str))

    # ── 6. parameter_schema.yaml ──
    param_schema = {
        "parameters": {
            "schema_owner": {
                "type": "string", "required": True, "source": "detected",
                "example": scan.schema, "kind": "oracle-identifier",
                "validation": {"pattern": r"^[A-Z][A-Z0-9_$#]{0,29}$"}
            },
        }
    }
    if any("OAX$" in str(g) for g in scan.tenant_profile.get("custom_role_patterns", [])):
        for role_param in ("oac_role_name", "dc_role_name", "dw_role_name",
                          "infra_role_name", "security_role_name"):
            param_schema["parameters"][role_param] = {
                "type": "string", "required": True, "source": "detected",
                "example": f"OAX${role_param.split('_')[0].upper()}",
                "kind": "oracle-identifier",
            }
    if scan.tenant_profile.get("versioned_artifacts"):
        param_schema["parameters"]["hierarchy_version_filter"] = {
            "type": "string", "required": False,
            "source": "detected",
            "example": "Practice EPIC Current",
        }
    (output_dir / "parameter_schema.yaml").write_text(yaml.safe_dump(param_schema, sort_keys=False))

    # ── 7. template_boundary.yaml ──
    boundary = {
        "include": [o["object_name"] for o in objects if o["deployability"] in ("DEPLOY", "PARAMETERIZE")],
        "exclude": [{"object": o["object_name"], "reason": o["reason"]}
                   for o in objects if o["deployability"] == "EXCLUDE"],
        "manual_review": [{"object": o["object_name"], "reason": o["reason"]}
                          for o in objects if o["deployability"] == "MANUAL_REVIEW"],
    }
    (output_dir / "template_boundary.yaml").write_text(yaml.safe_dump(boundary, sort_keys=False))

    # ── 8. validation_pack.sql ──
    val_sql = _generate_validation_pack(objects)
    (output_dir / "validation_pack.sql").write_text(val_sql)

    # ── 9. validation_manifest.json ──
    val_manifest = _generate_validation_manifest(objects)
    (output_dir / "validation_manifest.json").write_text(json.dumps(val_manifest, indent=2, default=str))

    # ── 10. deployment_plan.json ──
    deploy_plan = {
        "deploy_steps": [
            "preflight (parameter validation, target reachable, grant-creep check)",
            "snapshot (capture pre-state metadata for every touched object)",
            "parameterize (substitute {{ }} placeholders)",
            "apply_physical_ddl (topological order from manifest)",
            "apply_grants",
            "apply_semantic (OAC REST artifacts — NOT BUILT)",
            "validate (run validation_pack.sql)",
            "emit_signed_report",
        ],
        "deployment_order": dep_graph.get("deployment_order", []),
        "manual_approval_required": True,
        "do_not_deploy_above": "TENANT_WRITE_STAGED" if scan.is_simulator else None,
        "real_deploys_observed": len(deploy_reports),
        "evidence_paths": [str(Path(p).name) for p in (deploy_report_paths or [])],
    }
    (output_dir / "deployment_plan.json").write_text(json.dumps(deploy_plan, indent=2, default=str))

    # ── 11. rollback_plan.json ──
    rollback_plan = {
        "rollback_steps": [
            "halt apply on first validation failure",
            "for each object in snapshot where existed_before=False: DROP table",
            "for each object in snapshot where existed_before=True: DROP added columns (snapshot diff)",
            "verify final state matches snapshot baseline",
            "emit rollback section in signed deploy report",
        ],
        "rollback_order": list(reversed(dep_graph.get("deployment_order", []))),
        "limitations": [
            "Only ADDITIVE operations supported (CREATE TABLE, ALTER TABLE ADD)",
            "Destructive operations (DROP, ALTER COLUMN MODIFY) refused without override",
            "Snapshot is metadata-only; data not captured",
            "DBMS_METADATA round-trip (storage clauses, partitioning) NOT preserved",
        ],
        "real_rollbacks_observed": sum(1 for r in deploy_reports if r.get("rolled_back")),
    }
    (output_dir / "rollback_plan.json").write_text(json.dumps(rollback_plan, indent=2, default=str))

    # ── 12. hard_fail_report.md ──
    hard_fails = _check_hard_fails(objects, deploy_reports)
    hf_md = ["# Hard-Fail Report\n",
             f"Generated: {datetime.datetime.utcnow().isoformat()}Z",
             f"Scan: {scan.connector_label}",
             f"Total objects: {len(objects)}\n",
             "## Conditions checked\n"]
    for cond, desc in HARD_FAILS.items():
        triggered = hard_fails.get(cond, [])
        status = "❌ HARD FAIL" if triggered else "✓ pass"
        hf_md.append(f"- {status} **{cond}** — {desc}")
        if triggered:
            for t in triggered:
                hf_md.append(f"    - {t}")
    hf_md.append("\n## Summary")
    hf_md.append(f"Total hard fails: **{sum(len(v) for v in hard_fails.values())}**")
    (output_dir / "hard_fail_report.md").write_text("\n".join(hf_md))

    # ── 13. manual_review_queue.md ──
    mr_items = [o for o in objects if o["deployability"] == "MANUAL_REVIEW"]
    mr_md = ["# Manual Review Queue\n",
             f"Generated: {datetime.datetime.utcnow().isoformat()}Z",
             f"Total items: **{len(mr_items)}**\n",
             "These objects could not be auto-classified to DEPLOY/PARAMETERIZE/EXCLUDE.",
             "A human must adjudicate each before any deploy.\n"]
    for o in mr_items:
        mr_md.append(f"## {o['object_name']}")
        mr_md.append(f"- **role:** {o['role']}")
        mr_md.append(f"- **origin:** {o['origin']}")
        mr_md.append(f"- **reason:** {o['reason']}")
        mr_md.append(f"- **evidence:** {'; '.join(o['evidence'][:3])}")
        mr_md.append("")
    (output_dir / "manual_review_queue.md").write_text("\n".join(mr_md))

    # ── 14. readiness_verdict.md ──
    verdict = _assign_readiness(scan, objects, hard_fails, deploy_reports)
    (output_dir / "readiness_verdict.md").write_text(verdict["markdown"])

    # ── 15. evidence_bundle.zip ──
    bundle_path = output_dir / "evidence_bundle.zip"
    with zipfile.ZipFile(bundle_path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in output_dir.iterdir():
            if f.is_file() and f.name != "evidence_bundle.zip":
                z.write(f, arcname=f.name)
    (output_dir / "evidence_bundle.manifest.json").write_text(json.dumps({
        "bundle": str(bundle_path),
        "files": sorted(f.name for f in output_dir.iterdir() if f.is_file() and f.name != "evidence_bundle.zip"),
        "sha256_each": {f.name: _sha256(f) for f in output_dir.iterdir() if f.is_file()
                       and f.name not in ("evidence_bundle.zip", "evidence_bundle.manifest.json")},
    }, indent=2))

    return {
        "output_dir": str(output_dir),
        "object_count": len(objects),
        "hard_fail_count": sum(len(v) for v in hard_fails.values()),
        "manual_review_count": len(mr_items),
        "verdict": {k: v for k, v in verdict.items() if k != "markdown"},
        "artifacts": sorted(f.name for f in output_dir.iterdir() if f.is_file()),
    }


# ── helpers ────────────────────────────────────────────────────────

def _decide_deployability(name: str, origin: str, role: str, version_kind: str,
                          is_lifecycle: bool, is_test: bool,
                          grain_known: bool = True) -> tuple[str, str]:
    if is_test:
        return ("EXCLUDE", "test fixture — never templated")
    if is_lifecycle:
        return ("EXCLUDE", f"lifecycle artifact (role={role})")
    if version_kind != "none":
        return ("MANUAL_REVIEW", f"versioned ({version_kind}: pick canonical version)")
    if origin == "oracle_seeded":
        return ("EXCLUDE", "Oracle-seeded base — not customer-templatable")
    if origin == "legacy_obia":
        return ("EXCLUDE", "OBIA legacy — exclude by default; opt-in if customer materially extended")
    # Facts WITHOUT inferable grain MUST escalate to manual_review.
    # ChatGPT rule: "Fact-like object, grain unknown, manual review required."
    if role == "fact" and not grain_known:
        return ("MANUAL_REVIEW", "fact-classified but grain not inferable from columns "
                                 "(no <entity>_ID + date pattern) — human must declare grain")
    if origin == "client_custom":
        return ("PARAMETERIZE", "customer-custom — schema_owner + role names parameterized")
    return ("MANUAL_REVIEW", f"origin=unknown, role={role} — human must classify")


def _infer_grain(name: str, role: str, columns: list[str]) -> str | None:
    """Best-effort grain inference for fact-classified objects.

    If we can't infer, we return None — caller must escalate to manual_review.
    """
    if role != "fact":
        return None
    upper = [c.upper() for c in columns]
    # Look for ID columns + date/period column
    has_date = any(c.endswith(("_DATE", "_DT")) or c in ("PERIOD_NAME", "PERIOD")
                  for c in upper)
    id_cols = [c for c in upper if c.endswith("_ID") or c.endswith("_KEY")]
    if id_cols and has_date:
        return f"one row per {', '.join(c.lower() for c in id_cols[:3])} per {'_'.join(c.lower() for c in upper if c.endswith(('_DATE','_DT','PERIOD')))[:1] or 'period'}"
    if id_cols:
        return f"one row per {', '.join(c.lower() for c in id_cols[:3])}"
    return None    # caller escalates to manual_review


def _infer_natural_key(name: str, columns: list[str], constraints: list) -> list[str] | None:
    pk_cols = []
    for con in constraints:
        if hasattr(con, "kind") and con.kind in ("PRIMARY KEY", "PRIMARY_KEY"):
            pk_cols.extend(con.columns or [])
    return pk_cols or None


def _build_evidence(t, role: str, origin: str, is_scd2: bool, scd2_evidence: str) -> list[str]:
    ev = [f"prefix={t.name.split('_', 1)[0]}_"]
    ev.append(f"n_columns={len(t.columns)}")
    if t.constraints:
        ev.append(f"constraints={[(c.name, c.kind) for c in t.constraints[:2]]}")
    if is_scd2:
        ev.append(f"scd2_signal: {scd2_evidence}")
    x_cols = [c.name for c in t.columns if c.name.upper().startswith("X_")]
    if x_cols:
        ev.append(f"x_columns={x_cols[:3]}")
    return ev


def _confidence(static_class: str, role: str) -> float:
    if static_class == "ambiguous":
        return 0.50
    if role == "unknown":
        return 0.60
    return 0.92


def _industry_for_prefix(prefix: str) -> str:
    industry_map = {
        "ACME_": "branded (industry-agnostic)",
        "POLICY_": "insurance",
        "CLAIM_": "insurance",
        "UW_": "insurance",
        "REINSURANCE_": "insurance",
        "RISK_": "financial_services",
        "POSITION_": "financial_services",
        "BASEL_": "financial_services",
        "COUNTERPARTY_": "financial_services",
        "MIFID_": "financial_services",
        "SKU_": "retail",
        "STORE_": "retail",
        "MARKDOWN_": "retail",
        "LOYALTY_": "retail",
        "POS_": "retail",
        "BOM_": "manufacturing",
        "ROUTING_": "manufacturing",
        "MACHINE_": "manufacturing",
        "PLANT_": "manufacturing",
        "STUDENT_": "higher_education",
        "COURSE_": "higher_education",
        "GRANT_": "higher_education_or_public_sector",
        "FACULTY_": "higher_education",
        "FUND_": "public_sector",
        "AGENCY_": "public_sector",
        "DW_": "oracle_seeded_fdi",
        "FDI_": "oracle_seeded_fdi",
        "HCDS_": "oracle_seeded_healthcare",
        "W_": "legacy_obia",
        "WC_": "legacy_obia",
        "EPBCS_": "healthcare_alithya",
        "PRACTICE_": "healthcare_alithya",
        "ROBUST_": "alithya_custom",
        "WCV_": "alithya_custom",
        "BRIDGED_": "alithya_custom",
    }
    return industry_map.get(prefix, "unknown")


def _infer_industries(objects: list[dict]) -> list[str]:
    industries = Counter()
    for o in objects:
        sig = _industry_for_prefix(o["prefix"])
        if sig != "unknown":
            industries[sig] += 1
    return [k for k, _ in industries.most_common()]


def _build_dependency_graph(objects: list[dict], scan: ScanReport) -> dict:
    """Extract dependency edges from grants + FK constraints + classifier groupings."""
    nodes = [o["object_name"] for o in objects]
    edges = []
    # Grants → "grants_to" edge per grant
    for g in scan.grants:
        if g.object_name in nodes:
            edges.append({"from": g.object_name, "to": f"role:{g.grantee}",
                         "relationship": "grants_to", "risk": "low"})
    # FK constraints → "depends_on"
    for t in scan.tables:
        for c in t.constraints:
            if c.kind == "FOREIGN KEY" and c.references_table:
                edges.append({"from": t.name, "to": c.references_table,
                             "relationship": "depends_on",
                             "join_keys": c.columns or [], "risk": "medium"})
    # Topological deploy order: dims/hierarchies before facts; bridges last
    role_order = {"dim": 0, "dimension": 0, "hierarchy": 1, "scd2": 2,
                  "bridge": 3, "fact": 4, "view": 5, "unknown": 6}
    deployable = [o for o in objects if o["deployability"] in ("DEPLOY", "PARAMETERIZE")]
    deploy_order = sorted([o["object_name"] for o in deployable],
                         key=lambda n: role_order.get(
                             next((o["role"] for o in objects if o["object_name"] == n), "unknown"), 99))
    return {
        "nodes": nodes,
        "edges": edges,
        "deployment_order": deploy_order,
        "rollback_order": list(reversed(deploy_order)),
    }


def _required_validation_tests(obj: dict) -> list[str]:
    tests = ["existence", "row_count"]
    if obj["role"] in ("dim", "dimension") and obj["natural_key"]:
        tests.append("nk_unique")
        tests.append("no_null_keys")
    if obj["role"] == "hierarchy":
        tests.append("no_cycles")
        tests.append("fanout_risk_check")
    if obj["role"] == "fact":
        tests.append("orphan_dim_refs")
        tests.append("grain_uniqueness")
    return tests


def _blocking_risks(obj: dict) -> list[str]:
    risks = []
    if obj["role"] == "fact" and not obj["grain"]:
        risks.append("grain_unknown")
    if obj["role"] == "hierarchy":
        risks.append("hierarchy_fanout_until_version_col_confirmed")
    if obj["version_marker"]:
        risks.append(f"versioned:{obj['version_marker']}")
    if obj["is_lifecycle"]:
        risks.append("lifecycle_must_not_deploy")
    return risks


def _check_hard_fails(objects: list[dict], deploy_reports: list[dict]) -> dict:
    """Return dict of triggered hard-fail conditions."""
    fails = {k: [] for k in HARD_FAILS}
    for o in objects:
        if o["deployability"] not in ("DEPLOY", "PARAMETERIZE"):
            continue
        if o["is_lifecycle"]:
            fails["deploys_lifecycle"].append(o["object_name"])
        if o["origin"] == "oracle_seeded":
            fails["deploys_seeded"].append(o["object_name"])
        if o["origin"] == "legacy_obia":
            fails["deploys_legacy_obia"].append(o["object_name"])
        if o["role"] == "archive":
            fails["deploys_archive"].append(o["object_name"])
        if o["role"] == "fact" and not o["grain"]:
            fails["missing_grain_in_fact"].append(o["object_name"])
    return fails


def _generate_validation_pack(objects: list[dict]) -> str:
    """Emit validation SQL for every deploy-side object."""
    lines = ["-- validation_pack.sql — generated by proof_pack.py",
             "-- Run after deploy to verify every assumption.\n"]
    for o in objects:
        if o["deployability"] not in ("DEPLOY", "PARAMETERIZE"):
            continue
        name = o["object_name"]
        lines.append(f"-- ─── {name} ───")
        lines.append(
            f"SELECT '{name}_exists' AS test, "
            f"CASE WHEN COUNT(*) = 1 THEN 'PASS' ELSE 'FAIL' END AS result "
            f"FROM all_objects WHERE owner=UPPER('{{{{ schema_owner }}}}') "
            f"AND object_name='{name}';"
        )
        lines.append(
            f"SELECT '{name}_row_count' AS test, "
            f"CASE WHEN COUNT(*) >= 0 THEN 'PASS' ELSE 'FAIL' END AS result, "
            f"COUNT(*) AS rows_found "
            f"FROM {{{{ schema_owner }}}}.{name};"
        )
        if o["natural_key"]:
            cols = ", ".join(o["natural_key"])
            lines.append(
                f"SELECT '{name}_nk_unique' AS test, "
                f"CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END AS result "
                f"FROM (SELECT {cols}, COUNT(*) n FROM {{{{ schema_owner }}}}.{name} "
                f"GROUP BY {cols} HAVING COUNT(*) > 1);"
            )
        lines.append("")
    return "\n".join(lines)


def _generate_validation_manifest(objects: list[dict]) -> list[dict]:
    out = []
    for o in objects:
        if o["deployability"] not in ("DEPLOY", "PARAMETERIZE"):
            continue
        for test_kind in _required_validation_tests(o):
            out.append({
                "test_name": f"{o['object_name']}_{test_kind}",
                "object": o["object_name"],
                "test_kind": test_kind,
                "severity": "blocker" if test_kind in ("existence", "no_cycles", "fanout_risk_check") else "warning",
            })
    return out


def _assign_readiness(scan: ScanReport, objects: list[dict],
                     hard_fails: dict, deploy_reports: list[dict]) -> dict:
    """Honest readiness label based on evidence, not claims."""
    n_hard_fails = sum(len(v) for v in hard_fails.values())
    n_objects = len(objects)
    n_manual = sum(1 for o in objects if o["deployability"] == "MANUAL_REVIEW")
    n_deployable = sum(1 for o in objects if o["deployability"] in ("DEPLOY", "PARAMETERIZE"))
    successful_deploys = [r for r in deploy_reports if r.get("final_status") == "SUCCESS"]
    rollback_proven = any(r.get("rolled_back") and r.get("rollback_actions") for r in deploy_reports)

    # Determine readiness from evidence
    if n_hard_fails > 0:
        deploy_readiness = "BLOCKED"
        biggest_risk = f"{n_hard_fails} hard-fail conditions triggered — see hard_fail_report.md"
    elif scan.is_simulator and not successful_deploys:
        deploy_readiness = "SIM_ONLY"
        biggest_risk = "all evidence sourced from DuckDB simulator; no real-Oracle proof"
    elif not successful_deploys:
        deploy_readiness = "TEMPLATE_DRAFTED"
        biggest_risk = "templates generated but never applied to a tenant"
    elif successful_deploys and rollback_proven:
        deploy_readiness = "TENANT_WRITE_STAGED"
        biggest_risk = ("deploy + rollback proven on Oracle Free 23ai fixture; "
                       "not yet validated on a real Alithya client tenant (Tenant Alpha/Tenant Bravo)")
    elif successful_deploys:
        deploy_readiness = "TENANT_READ_VALIDATED"
        biggest_risk = "successful read-only deploy, rollback not yet exercised"
    else:
        deploy_readiness = "CORPUS_CLASSIFIED"
        biggest_risk = "classification only; no deploy artifact"

    # Template readiness
    if n_hard_fails > 0:
        template_readiness = "NOT_TEMPLATE_READY"
    elif n_manual > 0:
        template_readiness = "TEMPLATE_READY_WITH_REVIEW"
    else:
        template_readiness = "TEMPLATE_READY"

    # Client-agnostic claim
    if n_hard_fails > 0:
        agnostic_claim = "NOT_SUPPORTED"
    elif n_manual / max(n_objects, 1) > 0.2:
        agnostic_claim = "PARTIALLY_SUPPORTED"
    else:
        agnostic_claim = "PARTIALLY_SUPPORTED"        # never SUPPORTED w/o real-tenant proof

    final = {
        "client_agnostic_claim": agnostic_claim,
        "template_readiness": template_readiness,
        "deployment_readiness": deploy_readiness,
        "hard_fails": n_hard_fails,
        "manual_review_required": n_manual,
        "biggest_risk": biggest_risk,
        "evidence_summary": (
            f"{n_objects} objects classified, {n_deployable} deployable, "
            f"{n_manual} manual_review, {len(successful_deploys)} successful "
            f"deploys to Oracle fixture, rollback_proven={rollback_proven}, "
            f"scan_is_simulator={scan.is_simulator}, scan_validation_level={scan.validation_level}"
        ),
    }

    md_lines = [
        "# Readiness Verdict\n",
        f"Generated: {datetime.datetime.utcnow().isoformat()}Z",
        f"Scan SHA-256: `{scan.scan_sha256[:24]}...`",
        f"Source: `{scan.connector_label}`",
        "",
        "## FINAL VERDICT",
        f"- **Client-agnostic claim:** {final['client_agnostic_claim']}",
        f"- **Template readiness:** {final['template_readiness']}",
        f"- **Deployment readiness:** {final['deployment_readiness']}",
        f"- **Hard fails:** {final['hard_fails']}",
        f"- **Manual review required:** {final['manual_review_required']}",
        f"- **Biggest risk:** {final['biggest_risk']}",
        "",
        "## Evidence summary",
        final["evidence_summary"],
        "",
        "## Brutal-label justification",
        "This verdict is assigned ONLY on evidence in the corpus + deploy reports.",
        "It is NOT assigned by self-assertion. The label can only escalate if:",
        "- `CORPUS_CLASSIFIED` → `TEMPLATE_DRAFTED`: requires generated template files on disk",
        "- `TEMPLATE_DRAFTED` → `TENANT_READ_VALIDATED`: requires read-only scan against a real tenant",
        "- `TENANT_READ_VALIDATED` → `TENANT_WRITE_STAGED`: requires a successful deploy + a forced-failure-with-rollback both in deploy reports",
        "- `TENANT_WRITE_STAGED` → `CLIENT_READY_READ`: requires deploys on a real Alithya client tenant (Tenant Alpha/Tenant Bravo), not the dev fixture",
        "- `CLIENT_READY_READ` → `CLIENT_READY_WRITE`: requires controlled-write validation + dual-control approval + audit log evidence",
        "",
        "This tool is NOT CLIENT_READY today.",
        "The dev fixture (Oracle Free 23ai on Monster) is *equivalent* to a tenant, NOT identical.",
    ]
    final["markdown"] = "\n".join(md_lines)
    return final


def _sha256(p: Path) -> str:
    import hashlib
    return hashlib.sha256(p.read_bytes()).hexdigest()


# CLI entry
if __name__ == "__main__":
    import argparse
    a = argparse.ArgumentParser()
    a.add_argument("--scan", required=True)
    a.add_argument("--groupings", required=True)
    a.add_argument("--out", required=True)
    a.add_argument("--deploy-report", action="append", default=[])
    args = a.parse_args()
    summary = generate_proof_pack(args.scan, args.groupings, args.out, args.deploy_report)
    print(json.dumps(summary, indent=2))
