# Fixtures — the Dev Ladder

Three rungs, ordered by how close they get to client truth.

| Rung | Fixture | Speed | Captures | Promotes to |
|------|---------|------:|----------|-------------|
| 1 | **DuckDB simulator** | instant | tables, columns, X_* convention | `SIM_ONLY` |
| 2 | **Oracle Free 23ai** (Docker on Monster) | ~3-5 min boot, ~10s scans | tables, columns, indexes, **grants, OAX$ roles, DBMS_METADATA, real Oracle semantics** | `TENANT_READ_VALIDATED` |
| 3 | **Live OAC tenant** (Tenant Alpha, Tenant Bravo 807, client) | network-bound | everything above + **OAC REST layer** (semantic .smml, augmentations, workbooks, KPIs) | `CLIENT_READY_*` |

You should iterate on rung 1, validate on rung 2, and only touch rung 3
once you have a green TENANT_READ_VALIDATED template.

## Why this exists

Kimi K2's review flagged a real risk: a tool tested only against DuckDB will
emit Oracle DDL that runs cleanly in dev and **deadlocks or returns wrong
results** in production. Two specific gaps:

1. **DuckDB has no Oracle RBAC.** Grants/roles are synthetic. A template
   generated from a DuckDB scan can't have realistic grants.
2. **NULL handling, locking, PL/SQL.** DuckDB doesn't model Oracle's
   semantics — an empty string is not NULL on DuckDB, but it *is* on Oracle.

Rung 2 closes those gaps without burning a real ADW session.

## The same seed runs on both rungs

`seed_oracle.sql` is the canonical seed. It defines **five customer pattern
families side by side** so the broadened scanner+classifier exercise every
code path:

1. **Oracle FDI baseline** — `DW_*`, `FDI_*`, `HCDS_STG_*` (what every tenant ships with)
2. **Tenant Alpha-style** — `ROBUST_*`, `PRACTICE_*`, `WCV_DW_*`, `FAKE_*`, `EPBCS_*`
3. **Tenant Bravo 807-style** — `BRIDGED_*`, prefix-less names like `COST_CENTER_DH`, embedded marker `DW_PBCS_X_EPBCS_*`
4. **ACME-style branded** — `ACME_*` (no entry in static catalog — corpus learner must discover this)
5. **Z-shop style** — `Z_*` (minority pattern that does occur in the wild)

On Oracle Free the seed runs as-is. For DuckDB, `seed.py` preprocesses
the SQL (strips PL/SQL, GRANT, ALTER SESSION, etc., translates
`NUMBER(p,s)` → `DECIMAL(p,s)`) so the same logical fixture works.

## Rung 1: DuckDB (`practice fixture seed --target duckdb`)

```bash
practice fixture seed --target duckdb \
  --db ~/mcp-servers/fdi-simulator/fdi_simulator.duckdb
practice scan --connector duckdb \
  --db ~/mcp-servers/fdi-simulator/fdi_simulator.duckdb \
  --out /tmp/duck.json
```

The resulting `ScanReport` carries `is_simulator: true` and
`validation_level: SIM_ONLY`. Any template generated from it gets a
`SIM_ONLY.md` banner and refuses to promote past SIM_ONLY until
re-scanned against a higher rung.

## Rung 2: Oracle Free 23ai (`practice fixture up`)

This Mac has no Docker. Monster does (`100.66.205.88` on Tailscale, direct
path). `practice fixture up` delegates to `up_on_monster.sh` which:

1. Verifies Tailscale connectivity to Monster.
2. Syncs `oracle-free.compose.yml` + `seed_oracle.sql` to `~/fdi-practice-fixture/` on Monster via scp.
3. Runs `docker compose up -d` over `tailscale ssh`.
4. Polls the healthcheck for up to 7.5 min (first boot is slow — creates the CDB).
5. Prints the connect string when ready.

```bash
practice fixture up
# Wait for "✓ Oracle Free 23ai is healthy on Monster"
practice fixture seed --target oracle \
  --connect 'OAX_USER/AdminPass123@//100.66.205.88:1521/FREEPDB1'
practice scan --connector oracle \
  --connect 'OAX_USER/AdminPass123@//100.66.205.88:1521/FREEPDB1' \
  --schema OAX_USER \
  --out /tmp/real.json
```

Now `is_simulator: false` and `validation_level: TENANT_READ_VALIDATED`.
Templates generated here have no `SIM_ONLY.md` and CAN promote upward.

### What the Oracle Free fixture still doesn't have

It's RDBMS-truth, not FDI-truth. Specifically:

- **No OAC REST surface.** Subject areas in the seed are just rows in
  `FDI_SUBJECT_AREAS` — they don't have semantic models attached, no
  augmentations, no workbooks, no KPIs, no data filters. For those, you
  need an actual OAC tenant + the `OACRestConnector` (offline mode works
  for tests; live mode for real captures).
- **No FDI ETL pipelines.** Oracle Free has no `DBMS_DATA_MINING_TRANSFORM`,
  no FDI scheduler, no augmentation engine. The fact tables here are
  *populated by INSERT statements in the seed*, not by the real FDI ELT.
  If you're testing data-quality assertions that depend on FDI's ELT
  behavior, you need a real tenant.
- **No tablespace customization.** Everything lands in `USERS`. Real
  tenants partition across multiple tablespaces with storage clauses.

These remain gaps even on rung 2. Templates promoted past
`TENANT_READ_VALIDATED` to `TENANT_WRITE_STAGED` or higher MUST be
validated against rung 3.

## Rung 2 alternate: Personal OCI ADB (LH instance, already provisioned)

You have a STOPPED ADW on OCI under the DIRECTOR profile (`director93`
tenancy, `us-region-1`, free-tier). Starting it gives you real Oracle 23ai
*with no Docker Hub dependency at all* — useful when Monster's Docker Hub
pull is flaky (as seen 2026-04-22).

```bash
# Start the ADB
oracle --profile DIRECTOR db autonomous start --autonomous-database-id <LH-ocid>
# Download wallet → ~/.oracle/wallet_lh/
# Then run the seed:
practice fixture seed --target oracle \
  --connect 'OAX_USER/AdminPass123@oax_lh_medium' \
  --tns-admin ~/.oracle/wallet_lh
```

Same `validation_level: TENANT_READ_VALIDATED`, no container required.
Note: this consumes free-tier ADW hours — stop it (`oracle db autonomous stop`)
when not actively scanning.

## Rung 3: Live tenant

Out of scope for the fixture system — by definition you're paying real
session cost and dealing with real PII. The same `practice scan` /
`practice generate` CLI works against a live tenant; just point the
connect string at the wallet + TNS service.

```bash
practice scan --connector oracle \
  --connect 'CORY_RO/$pw@oax1111111111_medium' \
  --tns-admin ~/oracle/wallet_tenant_alpha \
  --sqlcl-path ~/tools/sqlcl/bin/sql \
  --out /tmp/tenant_alpha-live.json
```

## Tearing down

```bash
practice fixture down       # stops container, preserves volume
ssh monster 'docker volume rm fdi-practice-oracle-free-data'   # nukes the volume too
```

## Troubleshooting

- **"docker: command not found"** when running `up_on_monster.sh` directly —
  you're running it on this Mac, not Monster. Use `practice fixture up`
  which always goes through Tailscale SSH.
- **Healthcheck never goes green** — `tailscale ssh monster -- docker logs fdi-practice-oracle-free` to see Oracle init progress. First boot creates the CDB + PDB which takes 3-5 min on AMD Ryzen.
- **`SQLcl exited 1`** when seeding — connect-string user/password is wrong, or the host:port is unreachable from your Mac. Verify with `~/tools/sqlcl/bin/sql 'OAX_USER/AdminPass123@//100.66.205.88:1521/FREEPDB1'`.
- **Scan returns empty tables** — schema name is case-sensitive. Use `--schema OAX_USER` (uppercase).
