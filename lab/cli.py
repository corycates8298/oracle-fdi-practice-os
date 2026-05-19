"""cli.py — `practice` CLI for the FDI Practice OS lab.

Commands:
    practice scan      — discover everything in a tenant
    practice classify  — Claude-resolve ambiguous objects + suggest groupings
    practice generate  — build a parameterized template from a scan + grouping
    practice ls        — list customer-custom objects from a scan
    practice fixture   — manage dev fixtures (DuckDB simulator + Oracle Free 23ai)
    practice version   — print version
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
from pathlib import Path

from .connectors import DuckDBConnector, OracleSqlclConnector
from .scan import scan_tenant, generate_template_from_scan, ScanReport
from .scan.classifier import classify_ambiguous, apply_classifications
from .fixtures import seed_duckdb, seed_oracle_via_sqlcl
from .fixtures.seed import FIXTURE_DIR

log = logging.getLogger(__name__)


def _make_connector(args):
    if args.connector == "duckdb":
        if not args.db:
            sys.exit("--db <path> required for duckdb connector")
        return DuckDBConnector(args.db)
    if args.connector == "oracle":
        if not args.connect:
            sys.exit("--connect 'user/pw@tns' required for oracle connector")
        return OracleSqlclConnector(
            connect_string=args.connect,
            tns_admin=args.tns_admin,
            sqlcl_path=args.sqlcl_path,
        )
    sys.exit(f"unknown connector: {args.connector}")


# ── Commands ──────────────────────────────────────────────────────

def cmd_scan(args):
    out_path = Path(args.out).expanduser()
    with _make_connector(args) as conn:
        report = scan_tenant(conn, schema=args.schema)
    saved = report.save(out_path)
    s = report.stats
    print(f"✓ Scan complete → {saved}")
    print(f"  Connector:        {report.connector_label}")
    print(f"  Schema:           {report.schema}")
    print(f"  Scan SHA-256:     {report.scan_sha256[:24]}...")
    print(f"  Tables (total):   {s.n_tables_total}")
    print(f"  Tables (custom):  {s.n_tables_custom}")
    print(f"  Tables (seeded):  {s.n_tables_seeded}")
    print(f"  Tables (ambig):   {s.n_tables_ambiguous}")
    print(f"  Views (total):    {s.n_views_total}")
    print(f"  Views (custom):   {s.n_views_custom}")
    print(f"  X_ columns in seeded tables: {len(report.custom_columns_in_seeded)} tables affected")
    print(f"  Grants:           {s.n_grants}")
    print(f"  OAX$ roles:       {s.n_oax_roles}")
    print(f"  Subject areas:    {s.n_subject_areas}")
    print(f"  Augmentations:    {s.n_augmentations}")
    print(f"  Workbooks:        {s.n_workbooks}")


def cmd_classify(args):
    report = ScanReport.load(args.scan)
    print(f"Loaded scan from {args.scan}")
    print(f"  Ambiguous objects: {len(report.ambiguous_tables())}")
    result = classify_ambiguous(report)
    if not result.classifications and not result.template_groupings:
        print("  No classification performed (no ambiguous objects or API key missing)")
    else:
        apply_classifications(report, result)
        print(f"  ✓ Classified {len(result.classifications)} object(s) via {result.model_used}")
        print(f"  Tokens used: in={result.input_tokens} out={result.output_tokens}")
        if result.template_groupings:
            print()
            print("  Suggested template groupings:")
            for g in result.template_groupings:
                print(f"    - {g.get('suggested_id')} ({g.get('confidence', 0):.2f})")
                for t in g.get("tables", []):
                    print(f"        · {t}")
                if g.get("rationale"):
                    print(f"      rationale: {g['rationale'][:140]}")

    saved = report.save(args.scan)
    print(f"\n  Updated scan saved: {saved}")
    if args.output_groupings:
        Path(args.output_groupings).write_text(json.dumps(result.template_groupings, indent=2))
        print(f"  Groupings saved:    {args.output_groupings}")


def cmd_generate(args):
    report = ScanReport.load(args.scan)
    tables = args.tables.split(",") if args.tables else None
    if not tables and args.grouping_id:
        # Look up from a groupings file
        groupings = json.loads(Path(args.groupings_file).read_text()) if args.groupings_file else []
        match = next((g for g in groupings if g.get("suggested_id") == args.grouping_id), None)
        if not match:
            sys.exit(f"grouping '{args.grouping_id}' not found in groupings file")
        tables = match["tables"]
        if not args.template_id:
            args.template_id = args.grouping_id

    if not tables:
        sys.exit("specify --tables 'T1,T2,T3' or --grouping-id with --groupings-file")
    if not args.template_id:
        sys.exit("--template-id required")

    result = generate_template_from_scan(
        report=report,
        template_id=args.template_id,
        table_names=tables,
        output_root=args.output_root,
        template_name=args.template_name,
        template_version=args.version,
        authored_by=args.authored_by,
        description=args.description,
    )
    print(f"✓ Template generated: {result.template_dir}")
    print(f"  Tables included:    {result.tables_included}")
    print(f"  Parameters:         {result.parameters_extracted}")
    print(f"  Artifacts written:  {len(result.artifacts_written)}")
    for a in result.artifacts_written:
        print(f"    {a}")
    if result.skipped_with_reason:
        print(f"  Skipped: {result.skipped_with_reason}")


def cmd_fixture(args):
    """`practice fixture {up,seed,status,down}` — manage the dev fixture ladder."""
    op = args.fixture_op

    if op == "seed":
        if args.target == "duckdb":
            # Default DuckDB simulator path: honor env var, else use repo-local fallback.
            db_path = (args.db or os.environ.get("FDI_SIMULATOR_DB")
                       or str(Path.home() / "mcp-servers" / "fdi-simulator" / "fdi_simulator.duckdb"))
            spec = seed_duckdb(db_path)
            print(f"✓ DuckDB fixture seeded: {spec.label}")
            for n in spec.notes:
                print(f"  • {n}")
        elif args.target == "oracle":
            if not args.connect:
                sys.exit("--connect 'OAX_USER/pw@//host:1521/FREEPDB1' required for oracle target")
            spec = seed_oracle_via_sqlcl(
                connect_string=args.connect,
                sqlcl_path=args.sqlcl_path,
                tns_admin=args.tns_admin,
            )
            print(f"✓ Oracle fixture seeded: {spec.label}")
            for n in spec.notes:
                print(f"  • {n}")
        else:
            sys.exit(f"unknown --target: {args.target}")
        return

    if op == "up":
        # Delegates to the Monster deploy helper since this Mac has no Docker.
        script = FIXTURE_DIR / "up_on_monster.sh"
        if not script.exists():
            sys.exit(f"deploy script missing: {script}")
        print(f"Delegating to {script} (deploys to Monster via Tailscale)...")
        rc = subprocess.call(["bash", str(script), "up"])
        sys.exit(rc)

    if op == "down":
        script = FIXTURE_DIR / "up_on_monster.sh"
        rc = subprocess.call(["bash", str(script), "down"])
        sys.exit(rc)

    if op == "status":
        script = FIXTURE_DIR / "up_on_monster.sh"
        rc = subprocess.call(["bash", str(script), "status"])
        sys.exit(rc)

    if op == "info":
        print(f"FIXTURE_DIR: {FIXTURE_DIR}")
        print()
        print("Two-rung dev ladder:")
        print()
        print("  1. DuckDB simulator (fast, SIM_ONLY)")
        print("       practice fixture seed --target duckdb")
        print("       practice scan --connector duckdb --db ~/mcp-servers/fdi-simulator/fdi_simulator.duckdb --out /tmp/scan.json")
        print()
        print("  2. Oracle Database Free 23ai on Monster (TENANT_READ_VALIDATED)")
        print("       practice fixture up                    # deploys container on Monster via Tailscale")
        print("       practice fixture seed --target oracle --connect 'OAX_USER/AdminPass123@//100.66.205.88:1521/FREEPDB1'")
        print("       practice scan --connector oracle --connect 'OAX_USER/AdminPass123@//100.66.205.88:1521/FREEPDB1' --out /tmp/scan.json")
        print()
        print("Templates derived from DuckDB scans are watermarked SIM_ONLY and CANNOT be deployed to clients.")
        print("Templates derived from Oracle Free scans are watermarked TENANT_READ_VALIDATED and CAN promote upward.")
        return

    sys.exit(f"unknown fixture op: {op}")


def cmd_ls(args):
    report = ScanReport.load(args.scan)
    print(f"  Connector: {report.connector_label}")
    print(f"  Schema:    {report.schema}")
    print()
    custom = report.customer_custom_tables()
    print(f"Customer-custom tables ({len(custom)}):")
    for t in custom:
        print(f"  {t.kind:<10} {t.name:<35}  cols={len(t.columns):<3}  rows={t.row_count_estimate}")
    ambig = report.ambiguous_tables()
    if ambig:
        print()
        print(f"Ambiguous tables ({len(ambig)}) — run 'practice classify' to resolve:")
        for t in ambig:
            print(f"  {t.kind:<10} {t.name:<35}  cols={len(t.columns):<3}")
    if report.custom_columns_in_seeded:
        print()
        print(f"X_* columns inside seeded tables:")
        for tname, cols in report.custom_columns_in_seeded.items():
            print(f"  {tname}: {cols}")


# ── Entry point ───────────────────────────────────────────────────

def main():
    p = argparse.ArgumentParser(prog="practice", description="FDI Practice OS lab CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    # Shared connector args
    def _add_conn_args(parser):
        parser.add_argument("--connector", choices=["duckdb", "oracle"], default="duckdb")
        parser.add_argument("--db", help="DuckDB file path (for --connector duckdb)")
        parser.add_argument("--connect", help="Oracle connect string user/pw@tns")
        parser.add_argument("--tns-admin", help="TNS_ADMIN wallet path")
        parser.add_argument("--sqlcl-path", help="Override SQLcl path")
        parser.add_argument("--schema", help="Schema to scan (defaults to connector default)")

    s_scan = sub.add_parser("scan", help="Scan a tenant, save ScanReport JSON")
    _add_conn_args(s_scan)
    s_scan.add_argument("--out", required=True, help="Output ScanReport JSON path")
    s_scan.set_defaults(func=cmd_scan)

    s_cls = sub.add_parser("classify", help="Claude-resolve ambiguous objects + suggest template groupings")
    s_cls.add_argument("--scan", required=True, help="ScanReport JSON")
    s_cls.add_argument("--output-groupings", help="Write groupings JSON for use by 'generate'")
    s_cls.set_defaults(func=cmd_classify)

    s_gen = sub.add_parser("generate", help="Generate a parameterized template from a scan")
    s_gen.add_argument("--scan", required=True)
    s_gen.add_argument("--template-id", help="Template ID (e.g. practice-epic-cost-center)")
    s_gen.add_argument("--tables", help="Comma-separated table names to include")
    s_gen.add_argument("--grouping-id", help="Alternative: grouping ID from a classify --output-groupings file")
    s_gen.add_argument("--groupings-file", help="Groupings JSON (used with --grouping-id)")
    s_gen.add_argument("--output-root", default="./clients/_template/exports/",
                       help="Where to write the new template dir")
    s_gen.add_argument("--template-name")
    s_gen.add_argument("--version", default="0.1.0")
    s_gen.add_argument("--authored-by", default=os.environ.get("USER", "auto"))
    s_gen.add_argument("--description")
    s_gen.set_defaults(func=cmd_generate)

    s_ls = sub.add_parser("ls", help="List customer-custom objects from a scan")
    s_ls.add_argument("--scan", required=True)
    s_ls.set_defaults(func=cmd_ls)

    s_fx = sub.add_parser("fixture", help="Manage dev fixtures (DuckDB + Oracle Free 23ai on Monster)")
    s_fx_sub = s_fx.add_subparsers(dest="fixture_op", required=True)

    s_fx_info = s_fx_sub.add_parser("info", help="Show the fixture ladder + how to use it")
    s_fx_info.set_defaults(func=cmd_fixture)

    s_fx_up = s_fx_sub.add_parser("up", help="Deploy Oracle Free 23ai on Monster via Tailscale")
    s_fx_up.set_defaults(func=cmd_fixture)

    s_fx_seed = s_fx_sub.add_parser("seed", help="Load the multi-client diverse-pattern seed")
    s_fx_seed.add_argument("--target", choices=["duckdb", "oracle"], required=True)
    s_fx_seed.add_argument("--db", help="DuckDB file path (when --target duckdb)")
    s_fx_seed.add_argument("--connect", help="Oracle connect string (when --target oracle)")
    s_fx_seed.add_argument("--sqlcl-path", help="Override SQLcl binary path")
    s_fx_seed.add_argument("--tns-admin", help="TNS_ADMIN wallet directory")
    s_fx_seed.set_defaults(func=cmd_fixture)

    s_fx_status = s_fx_sub.add_parser("status", help="Check Oracle Free container status on Monster")
    s_fx_status.set_defaults(func=cmd_fixture)

    s_fx_down = s_fx_sub.add_parser("down", help="Tear down Oracle Free container (volume preserved)")
    s_fx_down.set_defaults(func=cmd_fixture)

    s_ver = sub.add_parser("version", help="Print version")
    s_ver.set_defaults(func=lambda a: print("FDI Practice OS 0.1.0"))

    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    args.func(args)


if __name__ == "__main__":
    main()
