"""deployer.py — Apply a parameterized template to an Oracle tenant.

Pipeline:
  1. PREFLIGHT: target reachable, user privs adequate, expected source views
     exist (if template depends on them), parameter validation
  2. SNAPSHOT: capture pre-state of every object the template will touch
     (for additive operations, snapshot is metadata-only: which objects+columns
     existed before). For destructive operations we refuse without explicit
     `--destructive` flag.
  3. APPLY: execute artifacts in topological order, capture stdout/stderr,
     stop on first failure
  4. VALIDATE: run validation.sql, capture pass/fail per test
  5. ROLLBACK on failure: replay snapshot to undo additive changes
  6. REPORT: emit signed deploy report (JSON + SHA256)

Limits (honest):
  - Only ADDITIVE operations supported safely: ALTER TABLE ADD, CREATE TABLE,
    CREATE VIEW. Destructive operations (DROP, ALTER COLUMN MODIFY type) raise.
  - Rollback for additive operations = DROP what was added. For full DDL state
    restore (storage clauses, partitioning), we'd need DBMS_METADATA round-trip
    which is left as a documented gap.
  - Snapshot is metadata-only. Data is NOT captured.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import logging
import re
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

from .manifest import Manifest, ParameterSchema, load_manifest, load_parameter_schema, topological_order
from .parameterizer import Parameterizer

log = logging.getLogger(__name__)


# Destructive DDL keywords we refuse to run without explicit override.
_DESTRUCTIVE_PATTERNS = [
    re.compile(r"\bDROP\s+(TABLE|VIEW|INDEX|SEQUENCE)\b", re.IGNORECASE),
    re.compile(r"\bTRUNCATE\b", re.IGNORECASE),
    re.compile(r"\bALTER\s+TABLE\s+\S+\s+DROP\b", re.IGNORECASE),
    re.compile(r"\bALTER\s+TABLE\s+\S+\s+MODIFY\b", re.IGNORECASE),
]


@dataclass
class SnapshotEntry:
    """Pre-deploy state of one object. Metadata only (no data)."""
    object_name: str
    object_type: str
    columns: list[dict] = field(default_factory=list)    # [{name, type, nullable, default}]
    existed_before: bool = True


@dataclass
class DeployStepResult:
    artifact: str
    sql_executed: str
    status: str               # 'pass' | 'fail' | 'skip'
    duration_ms: int = 0
    error: str | None = None


@dataclass
class ValidationResult:
    test_id: str
    status: str               # 'pass' | 'fail'
    output: str = ""


@dataclass
class DeployReport:
    deploy_id: str
    template_id: str
    template_version: str
    target_connect: str       # connect string (password redacted)
    target_schema: str
    parameters_hash: str
    started_at: str
    finished_at: str = ""
    preflight: str = "PENDING"
    snapshot: list[dict] = field(default_factory=list)
    apply_steps: list[dict] = field(default_factory=list)
    validation_results: list[dict] = field(default_factory=list)
    final_status: str = "PENDING"
    rolled_back: bool = False
    rollback_actions: list[str] = field(default_factory=list)
    manual_review_items: list[str] = field(default_factory=list)
    readiness_label: str = "TENANT_READ_VALIDATED"
    signature: str = ""       # SHA-256 of canonical JSON

    def to_canonical_json(self) -> str:
        """Canonical JSON for signing — sorted keys, no signature field."""
        body = {k: v for k, v in asdict(self).items() if k != "signature"}
        return json.dumps(body, sort_keys=True, default=str)

    def sign(self) -> str:
        self.signature = hashlib.sha256(self.to_canonical_json().encode()).hexdigest()
        return self.signature


def deploy_template(
    template_dir: str | Path,
    parameters: dict,
    target_connect: str,           # e.g. 'CCATES_FDI_RO/pw@//host:1521/PDB'
    sqlcl_path: str,
    target_schema: str,
    deploy_id: str | None = None,
    destructive_allowed: bool = False,
    dry_run: bool = False,
    sim_only_override: bool = False,
    target_readiness: str = "TENANT_READ_VALIDATED",
    report_dir: str | Path = "/tmp/deploys",
) -> DeployReport:
    """Apply a template, validate, rollback on failure, emit signed report."""
    if yaml is None:
        raise RuntimeError("PyYAML required")
    template_dir = Path(template_dir).expanduser().resolve()
    report_dir = Path(report_dir).expanduser().resolve()
    report_dir.mkdir(parents=True, exist_ok=True)

    deploy_id = deploy_id or f"deploy-{datetime.datetime.utcnow().strftime('%Y%m%d-%H%M%S')}-{hashlib.sha256(str(template_dir).encode()).hexdigest()[:8]}"

    # Redact password from connect string for logging
    redacted_connect = re.sub(r"/[^@]+@", "/[REDACTED]@", target_connect)
    log.info(f"deploy={deploy_id} template={template_dir.name} target={redacted_connect}")

    manifest = load_manifest(template_dir / "manifest.yaml")
    schema = load_parameter_schema(template_dir / "parameters.schema.yaml")
    pz = Parameterizer(manifest=manifest, schema=schema)

    # Build report scaffold
    report = DeployReport(
        deploy_id=deploy_id,
        template_id=manifest.id,
        template_version=manifest.version,
        target_connect=redacted_connect,
        target_schema=target_schema,
        parameters_hash=hashlib.sha256(
            json.dumps(parameters, sort_keys=True).encode()).hexdigest(),
        started_at=datetime.datetime.utcnow().isoformat(timespec="seconds") + "Z",
    )

    try:
        # ── 1. PREFLIGHT ─────────────────────────────────────────
        log.info("preflight...")
        errs = pz.validate_inputs(parameters)
        if errs:
            report.preflight = "FAIL"
            report.final_status = f"PREFLIGHT FAIL: {errs}"
            return _finalize(report, report_dir)

        # Readiness-level gate — refuse to deploy SIM_ONLY templates anywhere
        # client-side without explicit override.
        tmpl_readiness = (manifest.raw.get("template", {}).get("readiness", {})
                          if hasattr(manifest, "raw") else {})
        tmpl_level = tmpl_readiness.get("level") or "UNKNOWN"
        no_deploy_above = tmpl_readiness.get("do_not_deploy_above")
        report.readiness_label = tmpl_level
        # Order: SIM_ONLY < TENANT_READ_VALIDATED < TENANT_WRITE_STAGED < CLIENT_READY_READ < CLIENT_READY_WRITE
        _RUNG = ["SIM_ONLY", "TENANT_READ_VALIDATED", "TENANT_WRITE_STAGED",
                 "CLIENT_READY_READ", "CLIENT_READY_WRITE"]
        try:
            tmpl_idx = _RUNG.index(tmpl_level)
            tgt_idx = _RUNG.index(target_readiness)
        except ValueError:
            tmpl_idx, tgt_idx = 0, 0
        if tgt_idx > tmpl_idx and not sim_only_override:
            report.preflight = "FAIL"
            report.final_status = (
                f"PREFLIGHT FAIL: template readiness={tmpl_level!r} cannot deploy to "
                f"target readiness={target_readiness!r}. "
                f"Re-validate template against real Oracle first (regenerate from a "
                f"non-simulator scan) or pass sim_only_override=True."
            )
            return _finalize(report, report_dir)

        # Check target reachable via SQLcl probe
        ok, msg = _probe_connect(sqlcl_path, target_connect)
        if not ok:
            report.preflight = "FAIL"
            report.final_status = f"PREFLIGHT FAIL: target unreachable — {msg}"
            return _finalize(report, report_dir)
        report.preflight = "PASS"

        # ── 2. SNAPSHOT ──────────────────────────────────────────
        log.info("snapshot...")
        merged_params = pz.merged_inputs(parameters)
        target_objects = _objects_template_will_touch(template_dir, manifest, merged_params)
        for obj_name in target_objects:
            snap = _snapshot_object(sqlcl_path, target_connect, target_schema, obj_name)
            report.snapshot.append(asdict(snap))

        # ── 3. APPLY (topo-order) ────────────────────────────────
        log.info("apply...")
        order = topological_order(manifest)
        for artifact_file in order:
            raw = (template_dir / artifact_file).read_text()
            substituted, unresolved = pz.substitute(raw, merged_params)
            if unresolved:
                step = DeployStepResult(artifact=artifact_file, sql_executed="",
                                        status="fail", error=f"unresolved placeholders: {unresolved}")
                report.apply_steps.append(asdict(step))
                raise RuntimeError(f"unresolved placeholders in {artifact_file}: {unresolved}")
            # Destructive-DDL guard
            for pat in _DESTRUCTIVE_PATTERNS:
                if pat.search(substituted) and not destructive_allowed:
                    step = DeployStepResult(artifact=artifact_file, sql_executed=substituted,
                                            status="fail",
                                            error=f"destructive DDL detected (pattern={pat.pattern}); "
                                                  "set destructive_allowed=True to proceed")
                    report.apply_steps.append(asdict(step))
                    raise RuntimeError(step.error)

            if dry_run:
                report.apply_steps.append(asdict(DeployStepResult(
                    artifact=artifact_file, sql_executed=substituted, status="skip",
                    error="dry_run=True; not executed")))
                continue

            t0 = datetime.datetime.now()
            ok, output = _execute_sqlcl(sqlcl_path, target_connect, substituted)
            duration = int((datetime.datetime.now() - t0).total_seconds() * 1000)
            step = DeployStepResult(artifact=artifact_file, sql_executed=substituted[:500],
                                    status="pass" if ok else "fail", duration_ms=duration,
                                    error=None if ok else output[:500])
            report.apply_steps.append(asdict(step))
            if not ok:
                raise RuntimeError(f"apply failed for {artifact_file}: {output[:200]}")

        # ── 4. VALIDATE ──────────────────────────────────────────
        log.info("validate...")
        for v_spec in manifest.validation:
            v_file = template_dir / v_spec.file
            if not v_file.exists():
                continue
            v_sql, _ = pz.substitute(v_file.read_text(), merged_params)
            ok, output = _execute_sqlcl(sqlcl_path, target_connect, v_sql)
            # Parse PASS/FAIL from output
            parsed = _parse_validation_output(output)
            for r in parsed:
                report.validation_results.append(asdict(r))
            if any(r.status == "fail" for r in parsed):
                raise RuntimeError(f"validation failures in {v_spec.file}")

        # ── 5. SUCCESS ───────────────────────────────────────────
        report.final_status = "SUCCESS"

    except Exception as e:
        log.error(f"deploy failed: {e}; attempting rollback...")
        report.final_status = f"FAILED: {e}"
        _rollback(sqlcl_path, target_connect, report, target_schema)

    return _finalize(report, report_dir)


# ── Helpers ────────────────────────────────────────────────────────

def _probe_connect(sqlcl_path: str, connect_string: str) -> tuple[bool, str]:
    try:
        r = subprocess.run(
            [sqlcl_path, "-S", connect_string],
            input="select 1 from dual;\nexit;\n",
            capture_output=True, text=True, timeout=30,
        )
        if r.returncode != 0:
            return (False, r.stderr[:200])
        return (True, "OK")
    except Exception as e:
        return (False, str(e))


def _objects_template_will_touch(template_dir: Path, manifest: Manifest, params: dict) -> list[str]:
    """Parse every .sql artifact (post-substitution), extract table names from
    CREATE/ALTER statements. Substitution-first so that {{ schema_owner }}.TBL
    becomes OAX_USER.TBL before regex extraction."""
    from .parameterizer import Parameterizer
    from .manifest import load_parameter_schema
    schema_path = template_dir / "parameters.schema.yaml"
    if schema_path.exists():
        pz = Parameterizer(manifest=manifest, schema=load_parameter_schema(schema_path))
    else:
        pz = None

    objs = set()
    for a in manifest.artifacts:
        p = template_dir / a.file
        if not p.exists():
            continue
        sql = p.read_text()
        if pz:
            sql, _ = pz.substitute(sql, params)
        # Now sql has e.g. "ALTER TABLE OAX_USER.DW_AP_INVOICE_F ADD (...)"
        # CREATE: match optional "schema." prefix then table name
        for m in re.finditer(
                r"CREATE\s+(?:OR\s+REPLACE\s+)?(?:TABLE|VIEW|INDEX|SEQUENCE)\s+"
                r"(?:[\w$]+\.)?([\w$]+)",
                sql, re.IGNORECASE):
            objs.add(m.group(1))
        for m in re.finditer(
                r"ALTER\s+TABLE\s+(?:[\w$]+\.)?([\w$]+)", sql, re.IGNORECASE):
            objs.add(m.group(1))
    return sorted(objs)


def _snapshot_object(sqlcl_path: str, connect: str, schema: str, obj_name: str) -> SnapshotEntry:
    """Capture pre-state of one object. Returns a SnapshotEntry."""
    sql = (
        "set sqlformat json-formatted\n"
        f"select column_name, data_type, nullable, data_default, column_id "
        f"from all_tab_columns where owner = upper('{schema}') and table_name = '{obj_name}' "
        f"order by column_id;\nexit;\n"
    )
    ok, output = _execute_sqlcl(sqlcl_path, connect, sql, json_capture=True)
    if not ok:
        return SnapshotEntry(object_name=obj_name, object_type="UNKNOWN", existed_before=False)
    # Best-effort JSON parse
    m = re.search(r"\{[\s\S]*\}", output)
    if not m:
        return SnapshotEntry(object_name=obj_name, object_type="UNKNOWN", existed_before=False)
    try:
        data = json.loads(m.group(0))
        items = data.get("results", [{}])[0].get("items", [])
        if not items:
            return SnapshotEntry(object_name=obj_name, object_type="UNKNOWN", existed_before=False)
        cols = [{"name": r["column_name"], "type": r["data_type"],
                 "nullable": r.get("nullable") == "Y",
                 "default": r.get("data_default")} for r in items]
        return SnapshotEntry(object_name=obj_name, object_type="TABLE",
                             columns=cols, existed_before=True)
    except (json.JSONDecodeError, KeyError):
        return SnapshotEntry(object_name=obj_name, object_type="UNKNOWN", existed_before=False)


def _execute_sqlcl(sqlcl_path: str, connect: str, sql: str,
                  json_capture: bool = False) -> tuple[bool, str]:
    """Run a single SQL block via SQLcl. Returns (ok, combined-output)."""
    try:
        r = subprocess.run(
            [sqlcl_path, "-S", connect],
            input=sql + "\nexit;\n",
            capture_output=True, text=True, timeout=120,
        )
        out = (r.stdout or "") + (r.stderr or "")
        if r.returncode != 0 or "ORA-" in out:
            return (False, out)
        return (True, out)
    except Exception as e:
        return (False, str(e))


def _parse_validation_output(output: str) -> list[ValidationResult]:
    """Parse 'test_id, PASS|FAIL' lines from SQLcl output."""
    results = []
    for line in output.split("\n"):
        line = line.strip()
        # Look for the test_id followed by PASS or FAIL
        m = re.search(r"(\w+(?:_\w+)+)\s+(?:[,\s]+)?\s*(PASS|FAIL)", line)
        if m:
            results.append(ValidationResult(test_id=m.group(1), status=m.group(2).lower()))
    return results


def _rollback(sqlcl_path: str, connect: str, report: DeployReport, schema: str) -> None:
    """Best-effort rollback. For each object that did NOT exist in snapshot but
    DOES exist now (i.e. created by this deploy), DROP it. For ALTER TABLE ADD
    operations, drop the added columns based on snapshot diff."""
    report.rolled_back = True
    for snap_dict in report.snapshot:
        if not snap_dict["existed_before"]:
            # Was created by this deploy → drop it
            obj = snap_dict["object_name"]
            sql = f"DROP TABLE {schema}.{obj} CASCADE CONSTRAINTS PURGE;"
            ok, output = _execute_sqlcl(sqlcl_path, connect, sql)
            report.rollback_actions.append(f"DROP {obj}: {'OK' if ok else 'FAILED — ' + output[:100]}")
        else:
            # Pre-existed; check current state vs snapshot, drop ADDed columns
            sql_check = (
                "set sqlformat json-formatted\n"
                f"select column_name from all_tab_columns where owner=upper('{schema}') "
                f"and table_name='{snap_dict['object_name']}';\nexit;\n"
            )
            ok, output = _execute_sqlcl(sqlcl_path, connect, sql_check, json_capture=True)
            if not ok:
                report.rollback_actions.append(
                    f"could not snapshot post-state for {snap_dict['object_name']} during rollback")
                continue
            m = re.search(r"\{[\s\S]*\}", output)
            if not m:
                continue
            try:
                current = {r["column_name"] for r in json.loads(m.group(0)).get("results", [{}])[0].get("items", [])}
                before = {c["name"] for c in snap_dict["columns"]}
                added_cols = current - before
                for col in added_cols:
                    drop_sql = f"ALTER TABLE {schema}.{snap_dict['object_name']} DROP COLUMN {col};"
                    ok2, out2 = _execute_sqlcl(sqlcl_path, connect, drop_sql)
                    report.rollback_actions.append(
                        f"DROP COLUMN {snap_dict['object_name']}.{col}: "
                        f"{'OK' if ok2 else 'FAILED — ' + out2[:100]}"
                    )
            except (json.JSONDecodeError, KeyError):
                continue


def _finalize(report: DeployReport, report_dir: Path) -> DeployReport:
    report.finished_at = datetime.datetime.utcnow().isoformat(timespec="seconds") + "Z"
    report.sign()
    report_path = report_dir / f"{report.deploy_id}.json"
    report_path.write_text(json.dumps(asdict(report), indent=2, default=str))
    log.info(f"deploy report written: {report_path}")
    return report
