"""duckdb_conn.py — Connector against DuckDB (FDI Simulator).

Used for dev and CI. Not for production. Uses DuckDB's information_schema
and our simulator-specific tables (FDI_SUBJECT_AREAS, FDI_AUDIT_LOG).
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

import duckdb

from .base import (
    Connector, TableMeta, ColumnMeta, ConstraintMeta, IndexMeta,
    GrantMeta, RoleMeta, SubjectAreaMeta,
)

log = logging.getLogger(__name__)


class DuckDBConnector(Connector):
    def __init__(self, db_path: str | Path, read_only: bool = True):
        self.db_path = str(Path(db_path).expanduser().resolve())
        self.conn = duckdb.connect(self.db_path, read_only=read_only)
        self._label = f"duckdb://{os.path.basename(self.db_path)}"

    @property
    def label(self) -> str:
        return self._label

    def schemas(self) -> list[str]:
        rows = self.conn.execute("""
            SELECT DISTINCT schema_name FROM information_schema.schemata
            WHERE schema_name NOT IN ('information_schema', 'pg_catalog')
            ORDER BY schema_name
        """).fetchall()
        return [r[0] for r in rows]

    def tables(self, schema: str | None = None) -> list[TableMeta]:
        schema = schema or "main"
        # DuckDB stores info in information_schema
        rows = self.conn.execute("""
            SELECT table_schema, table_name, table_type
            FROM information_schema.tables
            WHERE table_schema = ? AND table_type IN ('BASE TABLE', 'VIEW')
            ORDER BY table_name
        """, [schema]).fetchall()

        tables = []
        for sch, name, kind in rows:
            cols = self._columns(sch, name)
            constraints = self._constraints(sch, name)
            indexes = self._indexes(sch, name)
            row_count = self._row_count(sch, name)
            tables.append(TableMeta(
                schema=sch,
                name=name,
                kind="TABLE" if kind == "BASE TABLE" else kind,
                columns=cols,
                constraints=constraints,
                indexes=indexes,
                row_count_estimate=row_count,
            ))
        return tables

    def _columns(self, schema: str, table: str) -> list[ColumnMeta]:
        rows = self.conn.execute("""
            SELECT column_name, data_type, is_nullable, column_default, ordinal_position
            FROM information_schema.columns
            WHERE table_schema = ? AND table_name = ?
            ORDER BY ordinal_position
        """, [schema, table]).fetchall()
        return [
            ColumnMeta(
                name=name,
                data_type=dt,
                nullable=(nullable == "YES"),
                default=default,
                position=pos,
                is_custom_x_prefix=name.startswith("X_"),
            )
            for name, dt, nullable, default, pos in rows
        ]

    def _constraints(self, schema: str, table: str) -> list[ConstraintMeta]:
        # DuckDB exposes constraints via duckdb_constraints()
        try:
            rows = self.conn.execute("""
                SELECT constraint_name, constraint_type, constraint_column_names
                FROM duckdb_constraints()
                WHERE schema_name = ? AND table_name = ?
            """, [schema, table]).fetchall()
            return [
                ConstraintMeta(
                    name=name or f"{table}_{kind.lower()}",
                    kind=kind,
                    table_name=table,
                    columns=list(cols) if cols else [],
                )
                for name, kind, cols in rows
            ]
        except duckdb.Error:
            return []

    def _indexes(self, schema: str, table: str) -> list[IndexMeta]:
        try:
            rows = self.conn.execute("""
                SELECT index_name, is_unique, expressions
                FROM duckdb_indexes()
                WHERE schema_name = ? AND table_name = ?
            """, [schema, table]).fetchall()
            return [
                IndexMeta(name=name, table_name=table, is_unique=bool(unique),
                          columns=list(expr) if expr else [],
                          is_primary=False)
                for name, unique, expr in rows
            ]
        except duckdb.Error:
            return []

    def _row_count(self, schema: str, table: str) -> int:
        try:
            row = self.conn.execute(f'SELECT count(*) FROM "{schema}"."{table}"').fetchone()
            return int(row[0])
        except duckdb.Error:
            return 0

    def grants(self, schema: str | None = None) -> list[GrantMeta]:
        # DuckDB has no real grant system — return empty
        return []

    def roles(self) -> list[RoleMeta]:
        # DuckDB has no roles — return empty
        return []

    def execute_select(self, sql: str, params: tuple | None = None) -> list[tuple]:
        if params:
            return self.conn.execute(sql, list(params)).fetchall()
        return self.conn.execute(sql).fetchall()

    def render_create_ddl(self, table: TableMeta) -> str:
        """Render a portable CREATE TABLE statement (target Oracle syntax)."""
        return _render_oracle_ddl(table)

    def subject_areas(self) -> list[SubjectAreaMeta]:
        """FDI Simulator stores subject areas in FDI_SUBJECT_AREAS."""
        try:
            rows = self.conn.execute("""
                SELECT subject_area_name, module, description, is_active
                FROM FDI_SUBJECT_AREAS
            """).fetchall()
            return [
                SubjectAreaMeta(
                    name=name, module=module, description=desc or "",
                    is_active=bool(active),
                    is_oracle_seeded=True,    # all simulator subject areas are seeded baseline
                )
                for name, module, desc, active in rows
            ]
        except duckdb.Error:
            return []

    def close(self) -> None:
        try:
            self.conn.close()
        except Exception:
            pass


def _render_oracle_ddl(table: TableMeta) -> str:
    """Render a CREATE TABLE in Oracle syntax (best-effort type mapping)."""
    lines = []
    if table.kind == "VIEW":
        lines.append(f"-- (view DDL not reconstructed from metadata alone; capture from source)")
        lines.append(f"-- CREATE VIEW {table.schema}.{table.name} AS ...")
        return "\n".join(lines)

    lines.append(f"CREATE TABLE {table.schema}.{table.name} (")
    col_defs = []
    for c in table.columns:
        otype = _map_to_oracle_type(c.data_type)
        nullable = "" if c.nullable else " NOT NULL"
        default = f" DEFAULT {c.default}" if c.default else ""
        col_defs.append(f"    {c.name:<28} {otype}{default}{nullable}")

    # primary key inline if exactly one
    pk_constraints = [c for c in table.constraints if c.kind in ("PRIMARY KEY", "PRIMARY_KEY")]
    if pk_constraints:
        pk = pk_constraints[0]
        cols = ", ".join(pk.columns)
        col_defs.append(f"    CONSTRAINT PK_{table.name} PRIMARY KEY ({cols})")

    lines.append(",\n".join(col_defs))
    lines.append(");")

    # Indexes
    for idx in table.indexes:
        if idx.is_primary:
            continue
        uniq = "UNIQUE " if idx.is_unique else ""
        cols = ", ".join(idx.columns) if idx.columns else ""
        lines.append(f"CREATE {uniq}INDEX {idx.name} ON {table.schema}.{table.name} ({cols});")

    return "\n".join(lines)


_TYPE_MAP = {
    # DuckDB → Oracle
    "INTEGER": "NUMBER(10,0)",
    "BIGINT": "NUMBER(19,0)",
    "SMALLINT": "NUMBER(5,0)",
    "VARCHAR": "VARCHAR2(4000)",
    "TEXT": "CLOB",
    "BOOLEAN": "NUMBER(1,0)",
    "DOUBLE": "BINARY_DOUBLE",
    "FLOAT": "BINARY_FLOAT",
    "REAL": "BINARY_FLOAT",
    "TIMESTAMP": "TIMESTAMP",
    "DATE": "DATE",
    "TIME": "VARCHAR2(20)",
    "DECIMAL": "NUMBER",
    "NUMERIC": "NUMBER",
    "UUID": "VARCHAR2(36)",
    "BLOB": "BLOB",
}


def _map_to_oracle_type(duck_type: str) -> str:
    duck_type = duck_type.upper().strip()
    if duck_type.startswith("DECIMAL") or duck_type.startswith("NUMERIC"):
        # DECIMAL(p,s) → NUMBER(p,s)
        if "(" in duck_type:
            return "NUMBER" + duck_type[duck_type.index("("):]
        return "NUMBER"
    if duck_type.startswith("VARCHAR"):
        if "(" in duck_type:
            return "VARCHAR2" + duck_type[duck_type.index("("):]
        return "VARCHAR2(4000)"
    if duck_type.startswith("CHAR"):
        return "CHAR" + duck_type[4:] if "(" in duck_type else "CHAR(1)"
    return _TYPE_MAP.get(duck_type, "VARCHAR2(4000)")
