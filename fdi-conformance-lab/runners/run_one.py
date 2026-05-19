"""run_one.py — Scan one tenant pack + emit classification artifacts.

Pipeline:
  1. Load tenant pack DDL into a fresh DuckDB
  2. Run scan_tenant on it (existing scanner)
  3. Run proof_pack on the scan + skip-classifier (use catalog+learner only)
  4. Emit results to fdi-conformance-lab/results/<pack_id>/
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

LAB_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = LAB_ROOT.parent
sys.path.insert(0, str(REPO_ROOT))

import duckdb
from lab.scan import scan_tenant
from lab.connectors import DuckDBConnector


# Oracle → DuckDB type translation (same as fixtures/seed.py but inline)
_TYPE_FIXES = [
    (re.compile(r"NUMBER\((\d+),(\d+)\)", re.IGNORECASE), r"DECIMAL(\1,\2)"),
    (re.compile(r"NUMBER\((\d+)\)", re.IGNORECASE), r"DECIMAL(\1,0)"),
    (re.compile(r"\bNUMBER\b", re.IGNORECASE), "BIGINT"),
    (re.compile(r"VARCHAR2\((\d+)\)", re.IGNORECASE), r"VARCHAR(\1)"),
    (re.compile(r"\bCLOB\b", re.IGNORECASE), "VARCHAR"),
]


def _oracle_to_duck(sql: str) -> str:
    for rx, repl in _TYPE_FIXES:
        sql = rx.sub(repl, sql)
    return sql


def run_one(pack_id: str, results_root: Path | None = None) -> dict:
    pack_dir = LAB_ROOT / "tenants" / pack_id
    if not pack_dir.exists():
        raise FileNotFoundError(f"unknown pack: {pack_id}")

    results_root = results_root or (LAB_ROOT / "results")
    out_dir = results_root / pack_id
    out_dir.mkdir(parents=True, exist_ok=True)

    # Step 1: load DDL into a fresh DuckDB
    db_path = out_dir / "scan.duckdb"
    if db_path.exists():
        db_path.unlink()
    conn = duckdb.connect(str(db_path))
    sql = _oracle_to_duck((pack_dir / "ddl" / "tables.sql").read_text())
    for stmt in sql.split(";"):
        # Strip leading comment lines (they're attached to the next statement
        # after `;`-split). Only keep the executable SQL body.
        lines = [l for l in stmt.split("\n")
                if not l.strip().startswith("--") and l.strip()]
        s = "\n".join(lines).strip()
        if s:
            try:
                conn.execute(s)
            except duckdb.Error as e:
                print(f"  skip stmt: {e} ({s[:60]!r})", file=sys.stderr)
    conn.close()

    # Step 2: run our scanner against the loaded DuckDB
    with DuckDBConnector(db_path) as c:
        report = scan_tenant(c, schema="main")
    scan_path = out_dir / "scan.json"
    report.save(scan_path)

    return {
        "pack_id": pack_id,
        "results_dir": str(out_dir),
        "scan_path": str(scan_path),
        "objects_scanned": len(report.tables),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("pack_id")
    args = ap.parse_args()
    r = run_one(args.pack_id)
    print(json.dumps(r, indent=2))
