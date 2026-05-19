"""Pluggable backend connectors for FDI Practice OS.

Two concrete implementations:
    DuckDBConnector       — for dev/test against the FDI Simulator
    OracleSqlclConnector  — for real deploys against Oracle ADW/FDI

The Connector abstract base class defines exactly what the scanner / generator
needs from any backend. New backends (Postgres, SQL Server, etc.) only need
to implement this surface.
"""
from .base import (
    Connector, TableMeta, ColumnMeta, GrantMeta, RoleMeta, ConstraintMeta,
    SubjectAreaMeta, AugmentationMeta, WorkbookMeta,
    KPIMeta, SemanticExtensionMeta, SecurityPredicateMeta,
)
from .duckdb_conn import DuckDBConnector
from .oracle_sqlcl import OracleSqlclConnector
from .oac_rest import OACRestConnector

__all__ = [
    "Connector",
    "TableMeta",
    "ColumnMeta",
    "GrantMeta",
    "RoleMeta",
    "ConstraintMeta",
    "SubjectAreaMeta",
    "AugmentationMeta",
    "WorkbookMeta",
    "KPIMeta",
    "SemanticExtensionMeta",
    "SecurityPredicateMeta",
    "DuckDBConnector",
    "OracleSqlclConnector",
    "OACRestConnector",
]
