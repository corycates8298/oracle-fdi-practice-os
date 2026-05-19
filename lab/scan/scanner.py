"""scanner.py — Discovery engine.

Connects via any Connector implementation, walks the tenant, and produces
a structured ScanReport containing every object, grant, role, and FDI-level
artifact (subject areas, augmentations, workbooks) it can see.

The report is the input to the classifier (Claude) and the template generator.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from ..connectors.base import (
    Connector, TableMeta, GrantMeta, RoleMeta,
    SubjectAreaMeta, AugmentationMeta, WorkbookMeta,
)
from .baseline import (
    classify_object, is_fdi_oax_role,
    is_oracle_seeded_object, is_customer_custom_object,
    is_customer_custom_column,
    learn_from_corpus, looks_like_test_fixture, TenantProfile,
)

log = logging.getLogger(__name__)


@dataclass
class ScanStats:
    n_tables_total: int = 0
    n_tables_custom: int = 0
    n_tables_seeded: int = 0
    n_tables_ambiguous: int = 0
    n_views_total: int = 0
    n_views_custom: int = 0
    n_x_columns_total: int = 0      # X_* columns INSIDE seeded tables (customer extensions)
    n_grants: int = 0
    n_oax_roles: int = 0
    n_subject_areas: int = 0
    n_augmentations: int = 0
    n_workbooks: int = 0


@dataclass
class ScanReport:
    """Full discovery output. Self-contained — can be serialized + re-loaded."""
    scanned_at: str
    connector_label: str
    schema: str
    tables: list[TableMeta] = field(default_factory=list)
    grants: list[GrantMeta] = field(default_factory=list)
    roles: list[RoleMeta] = field(default_factory=list)
    subject_areas: list[SubjectAreaMeta] = field(default_factory=list)
    augmentations: list[AugmentationMeta] = field(default_factory=list)
    workbooks: list[WorkbookMeta] = field(default_factory=list)
    stats: ScanStats = field(default_factory=ScanStats)
    classifications: dict[str, str] = field(default_factory=dict)
    """Map of table name → 'customer-custom' / 'oracle-seeded' / 'ambiguous'."""
    custom_columns_in_seeded: dict[str, list[str]] = field(default_factory=dict)
    """Map of seeded table name → list of X_* columns customer added."""
    tenant_profile: dict = field(default_factory=dict)
    """Corpus-inferred tenant naming conventions, role patterns, customization density.
    Populated by `learn_from_corpus()`. Fed to the Claude classifier for context."""
    is_simulator: bool = False
    """True when the scan came from a DuckDB simulator. Artifacts derived from a
    simulator scan are NOT client-ready by definition — they need TENANT_READ_VALIDATED
    promotion against a real Oracle tenant before any client deploy."""
    validation_level: str = "SIM_ONLY"
    """Promotion ladder rung: SIM_ONLY | TENANT_READ_VALIDATED | TENANT_WRITE_STAGED
    | CLIENT_READY_READ | CLIENT_READY_WRITE."""
    connector_gaps: list[str] = field(default_factory=list)
    """Surfaces this connector COULD NOT capture (e.g. 'grants', 'OAX$ roles',
    'OAC REST layer'). Used downstream by validator + leadership reporting."""
    scan_sha256: str = ""

    def compute_self_hash(self) -> str:
        payload = {k: v for k, v in asdict(self).items() if k != "scan_sha256"}
        canon = json.dumps(payload, sort_keys=True, default=str)
        self.scan_sha256 = hashlib.sha256(canon.encode()).hexdigest()
        return self.scan_sha256

    def customer_custom_tables(self) -> list[TableMeta]:
        return [t for t in self.tables if self.classifications.get(t.name) == "customer-custom"]

    def ambiguous_tables(self) -> list[TableMeta]:
        return [t for t in self.tables if self.classifications.get(t.name) == "ambiguous"]

    def save(self, path: str | Path) -> Path:
        p = Path(path).expanduser().resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        if not self.scan_sha256:
            self.compute_self_hash()
        p.write_text(json.dumps(asdict(self), indent=2, default=str))
        return p

    @classmethod
    def load(cls, path: str | Path) -> "ScanReport":
        p = Path(path).expanduser().resolve()
        data = json.loads(p.read_text())
        # Re-hydrate nested dataclasses
        tables = [TableMeta(**t) if not isinstance(t, TableMeta) else t for t in data.get("tables", [])]
        for t in tables:
            from ..connectors.base import ColumnMeta, ConstraintMeta, IndexMeta
            t.columns = [ColumnMeta(**c) if isinstance(c, dict) else c for c in t.columns]
            t.constraints = [ConstraintMeta(**c) if isinstance(c, dict) else c for c in t.constraints]
            t.indexes = [IndexMeta(**i) if isinstance(i, dict) else i for i in t.indexes]
        return cls(
            scanned_at=data.get("scanned_at", ""),
            connector_label=data.get("connector_label", ""),
            schema=data.get("schema", ""),
            tables=tables,
            grants=[GrantMeta(**g) if isinstance(g, dict) else g for g in data.get("grants", [])],
            roles=[RoleMeta(**r) if isinstance(r, dict) else r for r in data.get("roles", [])],
            subject_areas=[SubjectAreaMeta(**s) if isinstance(s, dict) else s for s in data.get("subject_areas", [])],
            augmentations=[AugmentationMeta(**a) if isinstance(a, dict) else a for a in data.get("augmentations", [])],
            workbooks=[WorkbookMeta(**w) if isinstance(w, dict) else w for w in data.get("workbooks", [])],
            stats=ScanStats(**data.get("stats", {})) if isinstance(data.get("stats"), dict) else ScanStats(),
            classifications=data.get("classifications", {}),
            custom_columns_in_seeded=data.get("custom_columns_in_seeded", {}),
            tenant_profile=data.get("tenant_profile", {}),
            is_simulator=data.get("is_simulator", False),
            validation_level=data.get("validation_level", "SIM_ONLY"),
            connector_gaps=data.get("connector_gaps", []),
            scan_sha256=data.get("scan_sha256", ""),
        )


def scan_tenant(connector: Connector, schema: str | None = None) -> ScanReport:
    """Walk the entire tenant under `connector` and produce a ScanReport.

    Steps:
      1. Pull tables/grants/roles/subject-areas/augmentations/workbooks via connector
      2. Apply static-catalog classifier
      3. Run the corpus learner to infer tenant-specific conventions
      4. Detect connector gaps (anything we couldn't see)
      5. Watermark as simulator-derived if the connector says so
    """
    schema = schema or _pick_default_schema(connector)
    log.info(f"Scanning {connector.label} schema={schema}")

    # Grant-creep check (Oracle SQLcl only) — refuses to scan if the connecting
    # user has more system privs / role grants than the bootstrap expected.
    if hasattr(connector, "check_grant_creep"):
        try:
            creep = connector.check_grant_creep()
            log.info(f"grant-creep check passed: {creep}")
        except RuntimeError as e:
            log.error(f"grant-creep check FAILED: {e}")
            raise

    tables = connector.tables(schema)
    grants = connector.grants(schema)
    roles = connector.roles()
    subject_areas = connector.subject_areas()
    augmentations = connector.augmentations()
    workbooks = connector.workbooks()

    # Heuristic classification per object name
    classifications: dict[str, str] = {}
    custom_columns_in_seeded: dict[str, list[str]] = {}
    for t in tables:
        c = classify_object(t.name)
        # Test/sandbox tables are flagged for caller awareness but still
        # classified as customer-custom (you DO want to know they exist).
        if c == "customer-custom" and looks_like_test_fixture(t.name):
            classifications[t.name] = "customer-custom"
        else:
            classifications[t.name] = c
        # Custom X_* columns inside seeded tables = customer extension we MUST capture
        if c == "oracle-seeded":
            x_cols = [col.name for col in t.columns if is_customer_custom_column(col.name)]
            if x_cols:
                custom_columns_in_seeded[t.name] = x_cols

    # Corpus learner — infer tenant-specific conventions
    profile = learn_from_corpus(
        table_names=[t.name for t in tables],
        role_names=[r.name for r in roles],
        schema_owner=schema,
    )

    # Connector gap detection — what surfaces did this connector NOT see?
    is_simulator = connector.label.startswith("duckdb://")
    connector_gaps: list[str] = []
    if is_simulator:
        connector_gaps.append("OAX$ roles + DBA_TAB_PRIVS grants (simulator does not model Oracle RBAC)")
        connector_gaps.append("DBMS_METADATA authoritative DDL (simulator emits portable approximations)")
        connector_gaps.append("Sequences, triggers, packages, materialized views (not in simulator schema)")
        connector_gaps.append("Oracle PL/SQL semantics, locking, NULL handling differences")
    if not subject_areas:
        connector_gaps.append("FDI_SUBJECT_AREAS (none captured — verify scan target)")
    if not augmentations:
        connector_gaps.append("OAC REST: data augmentations (requires OAC REST API connector)")
    if not workbooks:
        connector_gaps.append("OAC REST: DV workbooks (requires OAC REST API connector)")
    if not any("smml" in (sa.module or "").lower() or "smml" in (sa.name or "").lower() for sa in subject_areas):
        connector_gaps.append("OAC REST: semantic .smml extensions (requires OAC Semantic Modeler API)")

    stats = ScanStats(
        n_tables_total=sum(1 for t in tables if t.kind == "TABLE"),
        n_tables_custom=sum(1 for t in tables if t.kind == "TABLE"
                             and classifications.get(t.name) == "customer-custom"),
        n_tables_seeded=sum(1 for t in tables if t.kind == "TABLE"
                             and classifications.get(t.name) == "oracle-seeded"),
        n_tables_ambiguous=sum(1 for t in tables if t.kind == "TABLE"
                                and classifications.get(t.name) == "ambiguous"),
        n_views_total=sum(1 for t in tables if t.kind == "VIEW"),
        n_views_custom=sum(1 for t in tables if t.kind == "VIEW"
                            and classifications.get(t.name) == "customer-custom"),
        n_x_columns_total=sum(
            sum(1 for c in t.columns if c.is_custom_x_prefix) for t in tables
        ),
        n_grants=len(grants),
        n_oax_roles=sum(1 for r in roles if is_fdi_oax_role(r.name)),
        n_subject_areas=len(subject_areas),
        n_augmentations=len(augmentations),
        n_workbooks=len(workbooks),
    )

    report = ScanReport(
        scanned_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        connector_label=connector.label,
        schema=schema,
        tables=tables,
        grants=grants,
        roles=roles,
        subject_areas=subject_areas,
        augmentations=augmentations,
        workbooks=workbooks,
        stats=stats,
        classifications=classifications,
        custom_columns_in_seeded=custom_columns_in_seeded,
        tenant_profile={
            "inferred_custom_prefixes": profile.inferred_custom_prefixes,
            "inferred_seeded_prefixes": profile.inferred_seeded_prefixes,
            "schema_owner_guess": profile.schema_owner_guess,
            "custom_role_patterns": profile.custom_role_patterns,
            "customization_density": profile.customization_density,
            "table_role_distribution": profile.table_role_distribution,
            "identifier_style": profile.identifier_style,
            "has_legacy_obia": profile.has_legacy_obia,
            "versioned_artifacts": profile.versioned_artifacts,
            "lifecycle_artifacts": profile.lifecycle_artifacts,
            "notes": profile.notes,
        },
        is_simulator=is_simulator,
        validation_level="SIM_ONLY" if is_simulator else "TENANT_READ_VALIDATED",
        connector_gaps=connector_gaps,
    )
    report.compute_self_hash()
    return report


def _pick_default_schema(connector: Connector) -> str:
    schemas = connector.schemas()
    if not schemas:
        return "main"
    for preferred in ("OAX_USER", "main", "PUBLIC"):
        for s in schemas:
            if s.upper() == preferred.upper():
                return s
    return schemas[0]
