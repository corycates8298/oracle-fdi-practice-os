"""FDI Practice OS fixture toolkit.

Provides two dev fixtures with explicit tradeoffs:

  DuckDB Simulator (fast lane)
      Where: ~/mcp-servers/fdi-simulator/fdi_simulator.duckdb
      Use:   iteration, unit tests, fast pattern-matching dev
      Limit: NOT Oracle-truth — produces SIM_ONLY templates only
      Speed: instant

  Oracle Database Free 23ai (validation lane)
      Where: Docker container `fdi-practice-oracle-free` (gvenzl/oracle-free:23-slim)
      Use:   validating DDL, RBAC, DBMS_METADATA, NULL handling, PL/SQL
      Limit: still lacks OAC REST layer (need real OAC tenant for that)
      Speed: ~3-5 min first boot, then ~10s scans

  Live tenant (truth lane)
      Where: real OAC ADW (Tenant Alpha, Tenant Bravo 807, client)
      Use:   final validation before any client deploy
      Limit: real money, real session quota, real risk
      Speed: depends on network

Templates derived from each carry a `validation_level`:
  SIM_ONLY              ← DuckDB
  TENANT_READ_VALIDATED ← Oracle Free or live read-only scan
  TENANT_WRITE_STAGED   ← live tenant + dry-run apply
  CLIENT_READY_READ     ← human-approved
  CLIENT_READY_WRITE    ← human-approved + signed manifest

The CLI exposes `practice fixture` subcommands to manage the dual fixtures.
"""

from .seed import seed_duckdb, seed_oracle_via_sqlcl, FixtureSpec

__all__ = ["seed_duckdb", "seed_oracle_via_sqlcl", "FixtureSpec"]
