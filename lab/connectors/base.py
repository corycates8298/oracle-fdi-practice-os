"""base.py — Abstract Connector interface for FDI Practice OS scanner.

A connector is a thin abstraction over either:
  - Oracle ADW (FDI's underlying database) via SQLcl subprocess
  - DuckDB (the FDI Simulator) for development without an Oracle tenant

The scanner code calls only methods declared here. Adding a new backend
means implementing this protocol.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ColumnMeta:
    name: str
    data_type: str
    nullable: bool = True
    default: str | None = None
    position: int = 0
    comment: str | None = None
    is_custom_x_prefix: bool = False         # FDI convention: X_ prefix marks user customization


@dataclass
class ConstraintMeta:
    name: str
    kind: str                                  # PRIMARY KEY / UNIQUE / FOREIGN KEY / CHECK / RELY
    table_name: str
    columns: list[str] = field(default_factory=list)
    references_table: str | None = None
    references_columns: list[str] = field(default_factory=list)
    deferrable: bool = False
    status: str = "ENABLED"                    # ENABLED / DISABLED — Oracle distinguishes; useful for RELY constraints
    validated: bool = True


@dataclass
class IndexMeta:
    name: str
    table_name: str
    columns: list[str] = field(default_factory=list)
    is_unique: bool = False
    is_primary: bool = False
    is_user_defined: bool = True               # vs system-generated for PK


@dataclass
class TableMeta:
    schema: str
    name: str
    kind: str                                  # TABLE / VIEW / MATERIALIZED VIEW
    columns: list[ColumnMeta] = field(default_factory=list)
    constraints: list[ConstraintMeta] = field(default_factory=list)
    indexes: list[IndexMeta] = field(default_factory=list)
    comment: str | None = None
    row_count_estimate: int = 0
    last_ddl_time: str | None = None
    ddl: str | None = None                     # Reconstructed CREATE statement


@dataclass
class GrantMeta:
    grantee: str
    object_schema: str
    object_name: str
    privilege: str
    grantable: bool = False
    grantor: str | None = None


@dataclass
class RoleMeta:
    name: str
    is_oracle_default: bool = False
    member_count: int = 0


@dataclass
class SubjectAreaMeta:
    """OAC/FDI semantic-model subject area."""
    name: str
    module: str
    description: str = ""
    is_active: bool = True
    is_oracle_seeded: bool = True             # vs customer-created


@dataclass
class AugmentationMeta:
    """FDI Data Augmentation (custom dim/fact mapping)."""
    name: str
    source_table: str
    target_subject_area: str
    column_mappings: dict = field(default_factory=dict)
    is_active: bool = True


@dataclass
class WorkbookMeta:
    """OAC DV workbook."""
    name: str
    owner: str
    datasets: list[str] = field(default_factory=list)
    last_modified: str | None = None


@dataclass
class KPIMeta:
    """OAC KPI definition."""
    name: str
    subject_area: str
    formula: str
    target: str | None = None
    actual: str | None = None
    is_active: bool = True
    is_oracle_seeded: bool = False


@dataclass
class SemanticExtensionMeta:
    """A customer .smml (Semantic Model Markup Language) extension or override.

    Captured via OAC Semantic Modeler REST API. The blob is the actual XML/JSON
    payload — opaque to us but reproducible byte-for-byte on the target tenant.
    """
    name: str
    kind: str                                  # 'subject-area' / 'logical-table' / 'logical-column' / 'hierarchy'
    parent_subject_area: str = ""
    payload_format: str = "xml"               # 'xml' (.smml) or 'json'
    payload_sha256: str = ""
    payload_bytes: bytes | None = None         # may be omitted for ScanReport persistence
    last_modified: str | None = None
    author: str | None = None


@dataclass
class SecurityPredicateMeta:
    """OAC row-level / data-access security predicate (data filter)."""
    name: str
    subject_area: str
    predicate: str                             # SQL-ish filter expression
    applies_to_role: str                       # OAX$* role this scopes
    is_active: bool = True


class Connector(ABC):
    """Protocol every connector must implement."""

    @property
    @abstractmethod
    def label(self) -> str:
        """Human-friendly identifier (e.g. 'duckdb://fdi_simulator.duckdb' or 'oracle://OAX1111111111_medium')."""

    @abstractmethod
    def schemas(self) -> list[str]:
        """List schemas/namespaces."""

    @abstractmethod
    def tables(self, schema: str | None = None) -> list[TableMeta]:
        """List all tables + views in the schema, with columns/constraints/indexes populated."""

    @abstractmethod
    def grants(self, schema: str | None = None) -> list[GrantMeta]:
        """List grants on objects in this schema."""

    @abstractmethod
    def roles(self) -> list[RoleMeta]:
        """List database roles."""

    @abstractmethod
    def execute_select(self, sql: str, params: tuple | None = None) -> list[tuple]:
        """Run a read-only query and return rows."""

    @abstractmethod
    def render_create_ddl(self, table: TableMeta) -> str:
        """Reconstruct a CREATE TABLE/VIEW statement portable to the target."""

    # ── FDI / OAC layer (optional in connectors that don't have it) ───

    def subject_areas(self) -> list[SubjectAreaMeta]:
        """OAC semantic-model subject areas. Default: none (override in FDI-aware connectors)."""
        return []

    def augmentations(self) -> list[AugmentationMeta]:
        """FDI data augmentations. Default: none."""
        return []

    def workbooks(self) -> list[WorkbookMeta]:
        """OAC DV workbooks. Default: none."""
        return []

    def kpis(self) -> list[KPIMeta]:
        """OAC KPIs. Default: none (only OAC REST connector implements)."""
        return []

    def semantic_extensions(self) -> list[SemanticExtensionMeta]:
        """Customer .smml extensions captured via OAC Semantic Modeler REST.
        Default: none — only the OACRestConnector populates this surface."""
        return []

    def security_predicates(self) -> list[SecurityPredicateMeta]:
        """OAC row-level / data-access security predicates. Default: none."""
        return []

    # ── Lifecycle ──────────────────────────────────────────────────

    def close(self) -> None:
        """Close any open connection."""
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
