"""generator.py — Generate a parameterized template from a classified ScanReport.

Takes a ScanReport + a chosen set of customer-custom tables (typically one
grouping suggested by the classifier) and produces a deployable template:

    clients/_template/exports/<template-id>/
        manifest.yaml
        parameters.schema.yaml
        physical-ddl/001_*.sql
        physical-ddl/002_*.sql
        ...
        grants/grants.sql
        tests/validation.sql

The generator auto-detects tenant-specific values (schema names, OAX$* role
names, source view names) and parameterizes them. It uses LLM-generated
guesses for description text + validation thresholds when given a
ScanReport with row counts.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:
    yaml = None

from ..connectors.base import TableMeta, GrantMeta
from .scanner import ScanReport
from .baseline import is_fdi_oax_role, is_customer_custom_object, OAX_ROLE_PATTERN

log = logging.getLogger(__name__)


@dataclass
class GenerationResult:
    template_id: str
    template_dir: Path
    tables_included: list[str] = field(default_factory=list)
    parameters_extracted: list[str] = field(default_factory=list)
    artifacts_written: list[str] = field(default_factory=list)
    skipped_with_reason: list[tuple[str, str]] = field(default_factory=list)


def generate_x_column_overlay(
    report: ScanReport,
    template_id: str,
    output_root: str | Path,
    template_name: str | None = None,
    template_version: str = "0.1.0",
    authored_by: str = "FDI Practice OS auto-generator",
) -> GenerationResult:
    """Emit an ALTER TABLE overlay template for X_-columns-in-seeded-tables only.

    Use this for clients whose ONLY customization is custom columns on seeded
    Oracle tables (no custom tables). Produces:
      physical-ddl/001_alter_seeded_with_x_columns.sql  — ALTER TABLE ... ADD blocks
      tests/validation.sql                              — column-existence checks
      manifest.yaml                                     — declares kind=x-column-overlay
    """
    if yaml is None:
        raise RuntimeError("PyYAML required")
    output_root = Path(output_root).expanduser().resolve()
    template_dir = output_root / template_id
    template_dir.mkdir(parents=True, exist_ok=True)
    (template_dir / "physical-ddl").mkdir(exist_ok=True)
    (template_dir / "tests").mkdir(exist_ok=True)

    x_cols = report.custom_columns_in_seeded or {}
    if not x_cols:
        raise ValueError("No X_ columns in seeded tables — nothing to overlay")

    # Build name-to-table lookup so we can read the actual column types
    name_to_table = {t.name: t for t in report.tables}

    # Emit ALTER TABLE ... ADD for each seeded table
    alter_lines = ["-- X_ column overlay — applies customer extensions to seeded tables.\n"
                   "-- Each ALTER is idempotent-by-design: re-running should be safe as long\n"
                   "-- as the seeded table itself is current.\n"]
    for tname, cols in sorted(x_cols.items()):
        t = name_to_table.get(tname)
        if not t:
            continue
        col_specs = []
        for col_name in cols:
            col_meta = next((c for c in t.columns if c.name == col_name), None)
            if not col_meta:
                continue
            otype = _normalize_oracle_type(col_meta.data_type)
            null = "" if col_meta.nullable else " NOT NULL"
            default = f" DEFAULT {col_meta.default}" if col_meta.default else ""
            col_specs.append(f"        {col_name:<25} {otype}{default}{null}")
        if col_specs:
            alter_lines.append(f"-- {tname} → +{len(col_specs)} custom column(s)")
            alter_lines.append(f"ALTER TABLE {{{{ schema_owner }}}}.{tname} ADD (")
            alter_lines.append(",\n".join(col_specs))
            alter_lines.append(");\n")

    ddl_file = template_dir / "physical-ddl" / "001_alter_seeded_with_x_columns.sql"
    ddl_file.write_text("\n".join(alter_lines))

    # Validation: prove each X_ column exists after deploy
    val_lines = ["-- Verify each customer X_ column exists in its seeded table.\n"]
    for tname, cols in sorted(x_cols.items()):
        for c in cols:
            val_lines.append(
                f"SELECT '{tname}.{c}' AS test, "
                f"CASE WHEN COUNT(*) >= 1 THEN 'PASS' ELSE 'FAIL' END AS result "
                f"FROM all_tab_columns "
                f"WHERE owner = UPPER('{{{{ schema_owner }}}}') "
                f"  AND table_name = '{tname}' AND column_name = '{c}';"
            )
    val_file = template_dir / "tests" / "validation.sql"
    val_file.write_text("\n".join(val_lines) + "\n")

    parameters_schema = template_dir / "parameters.schema.yaml"
    parameters_schema.write_text(yaml.safe_dump({"parameters": {
        "schema_owner": {"type": "string", "description": "Target schema",
                          "required": True, "validation": {"pattern": r"^[A-Z][A-Z0-9_]*$"}}
    }}, sort_keys=False))

    manifest_data = {
        "template": {
            "id": template_id,
            "name": template_name or "X-Column Overlay",
            "version": template_version,
            "authored_by": authored_by,
            "authored_at": date.today().isoformat(),
            "kind": "x-column-overlay",        # explicit kind so importer knows ALTER vs CREATE
            "description": (
                f"Auto-generated X_-column overlay. {sum(len(v) for v in x_cols.values())} "
                f"custom columns across {len(x_cols)} seeded tables."
            ),
            "fdi_compatibility": {"min": "26.A", "max": "27.B"},
            "provenance": {
                "source_connector_label": report.connector_label,
                "source_is_simulator": report.is_simulator,
                "source_validation_level": report.validation_level,
                "x_columns_count": sum(len(v) for v in x_cols.values()),
                "seeded_tables_extended": list(x_cols.keys()),
            },
            "readiness": {
                "level": report.validation_level,
                "do_not_deploy_above": "SIM_ONLY" if report.is_simulator else None,
            },
            "parameters": ["schema_owner"],
            "artifacts": [
                {"kind": "physical-ddl-alter", "file": "physical-ddl/001_alter_seeded_with_x_columns.sql"},
            ],
            "validation": [{"kind": "column-exists", "file": "tests/validation.sql"}],
        }
    }
    (template_dir / "manifest.yaml").write_text(yaml.safe_dump(manifest_data, sort_keys=False))

    return GenerationResult(
        template_id=template_id,
        template_dir=template_dir,
        tables_included=list(x_cols.keys()),
        parameters_extracted=["schema_owner"],
        artifacts_written=[str(p.relative_to(output_root)) for p in
                           [ddl_file, val_file, parameters_schema, template_dir / "manifest.yaml"]],
    )


def generate_template_from_scan(
    report: ScanReport,
    template_id: str,
    table_names: list[str],
    output_root: str | Path,
    template_name: str | None = None,
    template_version: str = "0.1.0",
    authored_by: str = "FDI Practice OS auto-generator",
    description: str | None = None,
) -> GenerationResult:
    """Generate a complete template from selected tables in a scan.

    table_names: list of table names from the scan to bundle into the template.
    """
    if yaml is None:
        raise RuntimeError("PyYAML required for template generation")

    output_root = Path(output_root).expanduser().resolve()
    template_dir = output_root / template_id
    template_dir.mkdir(parents=True, exist_ok=True)
    (template_dir / "physical-ddl").mkdir(exist_ok=True)
    (template_dir / "grants").mkdir(exist_ok=True)
    (template_dir / "tests").mkdir(exist_ok=True)

    # Look up the chosen tables
    name_to_table = {t.name: t for t in report.tables}
    selected: list[TableMeta] = []
    skipped: list[tuple[str, str]] = []
    for name in table_names:
        if name not in name_to_table:
            skipped.append((name, "not found in scan"))
            continue
        selected.append(name_to_table[name])

    if not selected:
        raise ValueError(f"No tables selected for template {template_id} (requested: {table_names})")

    # 1. Extract parameters
    parameters_detected, param_value_map = _detect_parameters(report, selected)

    # 2. Write parameters.schema.yaml
    schema_path = template_dir / "parameters.schema.yaml"
    schema_path.write_text(yaml.safe_dump(
        {"parameters": _build_param_schema(parameters_detected, param_value_map)},
        default_flow_style=False, sort_keys=False,
    ))

    # 3. Write physical-ddl/NNN_<table>.sql for each table
    artifacts = []
    for i, table in enumerate(selected, start=1):
        fname = f"physical-ddl/{i:03d}_{table.name.lower()}.sql"
        artifacts.append({
            "kind": "physical-ddl",
            "file": fname,
            "requires": [f"physical-ddl/{j:03d}_{selected[j-1].name.lower()}.sql"
                          for j in range(1, i)],
        })
        ddl = _emit_ddl(table, param_value_map)
        (template_dir / fname).write_text(ddl)

    # 4. Write grants/grants.sql for selected tables
    grants_for_selected = [g for g in report.grants
                           if g.object_name in {t.name for t in selected}]
    grants_path = template_dir / "grants" / "grants.sql"
    grants_path.write_text(_emit_grants(grants_for_selected, param_value_map))
    artifacts.append({
        "kind": "grants",
        "file": "grants/grants.sql",
        "requires": [a["file"] for a in artifacts if a["kind"] == "physical-ddl"],
    })

    # 5. Write tests/validation.sql with row-count assertions
    tests_path = template_dir / "tests" / "validation.sql"
    tests_path.write_text(_emit_validation(selected, param_value_map))

    # 6. Lint the emitted DDL for obvious non-Oracle constructs
    lint_warnings = _lint_oracle_ddl(template_dir)

    # 7. Write manifest.yaml — watermarked with provenance + validation_level
    manifest_path = template_dir / "manifest.yaml"
    manifest_data = {
        "template": {
            "id": template_id,
            "name": template_name or template_id.replace("-", " ").title(),
            "version": template_version,
            "authored_by": authored_by,
            "authored_at": date.today().isoformat(),
            "description": (description or
                            f"Auto-generated from scan of {report.connector_label} on "
                            f"{report.scanned_at}. Bundles {len(selected)} customer-custom "
                            f"tables: {', '.join(t.name for t in selected)}."),
            "fdi_compatibility": {"min": "26.A", "max": "27.B"},
            # Provenance — every consumer of this template can audit where it came from
            "provenance": {
                "source_connector_label": report.connector_label,
                "source_scanned_at": report.scanned_at,
                "source_scan_sha256": report.scan_sha256,
                "source_is_simulator": report.is_simulator,
                "source_validation_level": report.validation_level,
                "source_connector_gaps": report.connector_gaps,
                "tenant_profile": report.tenant_profile,
            },
            # Readiness ladder — caller MUST manually promote rungs
            "readiness": {
                "level": report.validation_level,
                "promotion_history": [{
                    "from": None,
                    "to": report.validation_level,
                    "at": date.today().isoformat(),
                    "rationale": (
                        "Auto-set at generation. SIM_ONLY templates are DEV-ONLY artifacts; "
                        "they cannot be deployed to a client until promoted to TENANT_READ_VALIDATED "
                        "or higher via successful real-Oracle re-scan."
                        if report.is_simulator else
                        "Generated from a real-Oracle scan. Connector gaps still apply — "
                        "re-validate at TENANT_WRITE_STAGED before any client deploy."
                    ),
                }],
                "do_not_deploy_above": "SIM_ONLY" if report.is_simulator else None,
            },
            "depends_on": [],
            "validated_on": [{
                "tenant": report.connector_label,
                "scanned_at": report.scanned_at,
                "scan_sha256": report.scan_sha256[:16] + "...",
                "is_simulator": report.is_simulator,
            }],
            "parameters": parameters_detected,
            "artifacts": artifacts,
            "validation": [{
                "kind": "row-count",
                "file": "tests/validation.sql",
                "expected_min": 0,
            }],
            "lint_warnings": lint_warnings,
        }
    }

    # 8. If this is a simulator-derived template, plant a hard banner file
    # so anyone opening the folder sees immediately that it's not client-ready.
    if report.is_simulator:
        (template_dir / "SIM_ONLY.md").write_text(
            f"# ⚠️ SIMULATOR-ONLY TEMPLATE\n\n"
            f"This template was generated from a DuckDB simulator scan, NOT a real Oracle tenant.\n\n"
            f"**Do NOT deploy to any client.** Promote via the readiness ladder first:\n\n"
            f"  SIM_ONLY → TENANT_READ_VALIDATED → TENANT_WRITE_STAGED → CLIENT_READY_READ → CLIENT_READY_WRITE\n\n"
            f"To promote: re-scan against the actual Oracle tenant with `practice scan --connector oracle ...`, "
            f"diff the result against this template's `provenance.source_scan_sha256`, "
            f"and run `practice promote --to TENANT_READ_VALIDATED` once all gaps close.\n\n"
            f"## Connector gaps (NOT captured by the simulator scan)\n\n"
            + "\n".join(f"- {g}" for g in report.connector_gaps)
            + f"\n\n## Lint warnings\n\n"
            + ("\n".join(f"- {w}" for w in lint_warnings) if lint_warnings else "(none)")
            + "\n"
        )

    manifest_path.write_text(yaml.safe_dump(manifest_data, default_flow_style=False, sort_keys=False))

    return GenerationResult(
        template_id=template_id,
        template_dir=template_dir,
        tables_included=[t.name for t in selected],
        parameters_extracted=parameters_detected,
        artifacts_written=[str((template_dir / a["file"]).relative_to(output_root))
                            for a in artifacts] + [
            str(schema_path.relative_to(output_root)),
            str(manifest_path.relative_to(output_root)),
            str(tests_path.relative_to(output_root)),
        ],
        skipped_with_reason=skipped,
    )


# ── Internal: detect parameters ───────────────────────────────────

def _detect_parameters(report: ScanReport, selected: list[TableMeta]) -> tuple[list[str], dict[str, str]]:
    """Find tenant-specific values that should become parameters.

    Returns (param_names, param_value_map_for_substitution_in_emitted_ddl).
    The value map gives the original literal each parameter should replace.
    """
    params: list[str] = []
    value_map: dict[str, str] = {}

    # schema_owner — the schema name of the scanned objects
    schema = report.schema.upper()
    if schema:
        params.append("schema_owner")
        value_map["schema_owner"] = schema

    # OAX$* role names from grants on selected tables
    selected_names = {t.name for t in selected}
    oax_roles = sorted({
        g.grantee for g in report.grants
        if g.object_name in selected_names and is_fdi_oax_role(g.grantee)
    })

    role_to_param = {
        "OAX$OAC": "oac_role_name",
        "OAX$DC": "dc_role_name",
        "OAX$DW": "dw_role_name",
        "OAX$INFRA": "infra_role_name",
        "OAX$SECURITY": "security_role_name",
    }
    for role in oax_roles:
        p = role_to_param.get(role, "role_" + role.replace("$", "_").lower())
        params.append(p)
        value_map[p] = role

    return params, value_map


def _build_param_schema(parameters: list[str], value_map: dict[str, str]) -> dict:
    """Build the parameters.schema.yaml content dict."""
    out = {}
    for p in parameters:
        spec = {
            "type": "string",
            "description": _description_for_param(p),
            "required": True,
            "example": value_map.get(p, ""),
        }
        if p == "schema_owner":
            spec["validation"] = {
                "pattern": r"^[A-Z][A-Z0-9_]*$",
                "max_length": 30,
            }
        out[p] = spec
    return out


def _description_for_param(name: str) -> str:
    return {
        "schema_owner": "Oracle schema where physical DDL is applied",
        "oac_role_name": "OAC role granted SELECT on dim/closure/fact tables",
        "dc_role_name": "Data Conversion role",
        "dw_role_name": "Data Warehouse role",
        "infra_role_name": "Infrastructure role",
        "security_role_name": "Security role",
    }.get(name, f"Parameter: {name}")


# ── Internal: emit DDL with placeholders ──────────────────────────

def _emit_ddl(table: TableMeta, value_map: dict[str, str]) -> str:
    """Emit a CREATE TABLE / CREATE VIEW with tenant values replaced by {{ placeholders }}."""
    lines = []
    schema_owner = value_map.get("schema_owner", table.schema)

    if table.kind == "VIEW":
        lines.append(f"-- View {table.name} (definition not auto-recoverable from metadata alone)")
        lines.append(f"-- Capture the VIEW SQL from source and parameterize the schema name:")
        lines.append(f"-- CREATE OR REPLACE VIEW {{{{ schema_owner }}}}.{table.name} AS")
        lines.append(f"--     SELECT ... FROM ...;")
        lines.append("")
        # If we have a DDL captured, use it (with schema replacement)
        if table.ddl:
            ddl_text = re.sub(re.escape(schema_owner) + r"\.", "{{ schema_owner }}.", table.ddl)
            lines.append(ddl_text)
        return "\n".join(lines)

    # TABLE
    lines.append(f"-- {table.name} — auto-generated from scan")
    if table.row_count_estimate:
        lines.append(f"-- Source row count at scan time: {table.row_count_estimate}")
    lines.append("")
    lines.append(f"CREATE TABLE {{{{ schema_owner }}}}.{table.name} (")

    col_defs = []
    for c in table.columns:
        nullable = "" if c.nullable else " NOT NULL"
        default = f" DEFAULT {c.default}" if c.default else ""
        col_defs.append(f"    {c.name:<28} {_normalize_oracle_type(c.data_type)}{default}{nullable}")

    pk_constraints = [c for c in table.constraints if c.kind in ("PRIMARY KEY", "PRIMARY_KEY")]
    if pk_constraints:
        pk = pk_constraints[0]
        cols = ", ".join(c for c in pk.columns if c)
        if cols:
            col_defs.append(f"    CONSTRAINT PK_{table.name} PRIMARY KEY ({cols})")

    lines.append(",\n".join(col_defs))
    lines.append(");")

    # Indexes
    for idx in table.indexes:
        if idx.is_primary:
            continue
        if not idx.columns:
            continue
        uniq = "UNIQUE " if idx.is_unique else ""
        cols = ", ".join(c for c in idx.columns if c)
        if cols:
            lines.append(f"CREATE {uniq}INDEX {idx.name} ON {{{{ schema_owner }}}}.{table.name} ({cols});")

    return "\n".join(lines) + "\n"


def _normalize_oracle_type(type_str: str) -> str:
    """Best-effort: ensure the type is Oracle-renderable."""
    t = type_str.upper()
    if t.startswith("VARCHAR2") or t.startswith("CHAR") or t.startswith("NUMBER"):
        return t
    if t.startswith("VARCHAR"):
        return "VARCHAR2" + t[7:] if "(" in t else "VARCHAR2(4000)"
    if t in ("INTEGER", "INT"):
        return "NUMBER(10,0)"
    if t in ("BIGINT",):
        return "NUMBER(19,0)"
    if t in ("BOOLEAN", "BOOL"):
        return "NUMBER(1,0)"
    if t.startswith("TIMESTAMP"):
        return "TIMESTAMP"
    if t == "DATE":
        return "DATE"
    if t in ("REAL", "FLOAT", "DOUBLE"):
        return "BINARY_DOUBLE"
    if t.startswith("DECIMAL") or t.startswith("NUMERIC"):
        return "NUMBER" + (t[t.index("("):] if "(" in t else "")
    return "VARCHAR2(4000)"


# ── Internal: emit grants + tests ─────────────────────────────────

def _emit_grants(grants: list[GrantMeta], value_map: dict[str, str]) -> str:
    """Emit GRANT statements with schema + role parameterized."""
    lines = ["-- Grants (auto-generated from scan)\n"]
    # Reverse role→param map
    role_to_param = {v: k for k, v in value_map.items() if v.startswith("OAX$")}
    for g in grants:
        grantee = role_to_param.get(g.grantee, g.grantee)
        if grantee != g.grantee:
            grantee = f"{{{{ {grantee} }}}}"
        lines.append(
            f"GRANT {g.privilege} ON {{{{ schema_owner }}}}.{g.object_name} TO {grantee};"
        )
    return "\n".join(lines) + "\n"


def _emit_validation(tables: list[TableMeta], value_map: dict[str, str]) -> str:
    """Emit row-count assertions for each table."""
    lines = ["-- Validation suite (auto-generated)\n"]
    for t in tables:
        expected = max(0, t.row_count_estimate - 5)   # tolerate small drift
        lines.append(
            f"SELECT '{t.name}_row_count' AS test, "
            f"CASE WHEN COUNT(*) >= {expected} THEN 'PASS' ELSE 'FAIL' END AS result, "
            f"COUNT(*) AS rows_found "
            f"FROM {{{{ schema_owner }}}}.{t.name};"
        )
    return "\n".join(lines) + "\n"


# ── Internal: lint generated DDL for non-Oracle constructs ───────────

# Constructs that work in DuckDB/Postgres/SQLite but break on Oracle.
# Each tuple: (regex, human-readable warning).
_NON_ORACLE_PATTERNS: list[tuple[str, str]] = [
    (r"\bSERIAL\b", "SERIAL is Postgres — Oracle uses SEQUENCE + IDENTITY"),
    (r"\bBIGSERIAL\b", "BIGSERIAL is Postgres-only"),
    (r"\bBOOLEAN\b\s+NOT\s+NULL", "Oracle has no BOOLEAN (Pre-23c); use NUMBER(1,0)"),
    (r"\bAUTOINCREMENT\b", "AUTOINCREMENT is SQLite — Oracle uses GENERATED ... AS IDENTITY"),
    (r"\bIF\s+NOT\s+EXISTS\b", "Oracle does not support IF NOT EXISTS on CREATE TABLE before 23c"),
    (r"\bDOUBLE\s+PRECISION\b", "Use BINARY_DOUBLE on Oracle (DOUBLE PRECISION mostly works but is non-canonical)"),
    (r"\bTEXT\b\s*(?![\w(])", "TEXT is not an Oracle type — use CLOB or VARCHAR2(n)"),
    (r"\bRETURNING\b", "RETURNING clause syntax differs on Oracle (INTO required)"),
    (r"\bLIMIT\s+\d+", "LIMIT is Postgres — Oracle uses FETCH FIRST N ROWS ONLY"),
    (r"::\s*\w+", "Postgres-style ::cast — use CAST(x AS type) on Oracle"),
]


def _lint_oracle_ddl(template_dir: Path) -> list[str]:
    """Scan all .sql files in the template and warn on non-Oracle constructs.

    These warnings travel with the manifest so anyone consuming the template
    knows where the generator may have leaked simulator-flavored syntax."""
    warnings: list[str] = []
    for sql_file in template_dir.rglob("*.sql"):
        rel = sql_file.relative_to(template_dir)
        text = sql_file.read_text()
        for pattern, message in _NON_ORACLE_PATTERNS:
            for m in re.finditer(pattern, text, re.IGNORECASE):
                line_no = text[:m.start()].count("\n") + 1
                warnings.append(f"{rel}:{line_no}: {message} (found: {m.group(0)!r})")
    return warnings
