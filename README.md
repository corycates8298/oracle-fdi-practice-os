# oracle-fdi-practice-os

Oracle FDI conformance lab and deployment tool. Tests grants, dialect correctness, credential isolation, and schema validity against simulated and live tenants before anything touches production.

## Why this exists

FDI (Fusion Data Intelligence) deployments are high-risk. Wrong grants break tenant isolation. Oracle-vs-DuckDB dialect mismatches produce silent wrong answers. Credential leaks in environment variables reach production. Hostile schema names crash parsers. This tool catches all of those failures locally, before they happen.

## Architecture

```
clients/_template/       parameterized DDL, grants, manifest
        |
        v
lab/ (practice CLI)      scan -> classify -> generate -> fixture
        |
        v
harness/                 certify (9 dialect traps, permission matrix,
        |                env leak injection, hostile schemas, behavioral diffs)
        v
fdi-conformance-lab/     6 multi-tenant profiles, 12 negative controls,
        |                semantic models, mutation variants
        v
frontend/                UI kit: CommandCenter, HarnessConsole, LivingTwin,
                         ProofPackStudio, ReadinessLadder
```

## Components

**harness/** -- Conformance certification engine.
`certify.py` runs the full suite and emits CERTIFIED or FAILED.
Includes `dialect_torture.py` (9 Oracle-vs-DuckDB trap cases: CONNECT BY, NVL2, DECODE, etc.), `permission_matrix.py`, `env_leak_injector.py`, `oac_auth_mock.py`, `behavioral_diff.py`, `performance_traps.py`, and hostile schema generators.

**fdi-conformance-lab/** -- Multi-tenant test fixtures.
Six tenant profiles: healthcare, insurance, manufacturing, hierarchy-heavy, hostile-name, plus mutation variants (fanout-injected, renamed, secret-injected). Each tenant ships DDL, metadata CSVs (ALL_OBJECTS, ALL_TAB_COLUMNS, ALL_TAB_PRIVS), semantic models, and workbook manifests. Twelve negative control tests cover credential leak, privilege escalation, prod publish without approval, and more.

**lab/** -- The `practice` CLI.
Commands: `scan`, `classify`, `generate`, `ls`, `fixture`, `version`.
Connectors: DuckDB for local simulation, Oracle SQLcl for live tenants.
Includes an Oracle dialect linter, grant-creep detection, OAC concierge integration, proof-pack generation, and the readiness ladder.

**frontend/** -- UI kit and presentation deck.
Custom design system with SVG icons for FDI artifact types. Components: CommandCenter, HarnessConsole, LivingTwin, ProofPackStudio, ReadinessLadder.

## Readiness ladder

Twelve rungs from local simulation to production write access:

```
 1. CORPUS_CLASSIFIED
 2. TEMPLATE_DRAFTED
 3. ORACLE_FIXTURE_WRITE_STAGED
 4. FDI_CONFORMANCE_CERTIFIED
 5. OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED
 6. OAC_AUTH_FLOW_VALIDATED
 7. OAC_LIVE_API_READ_VALIDATED
 8. OAC_LIVE_IMPORT_VALIDATED
 9. OAC_LIVE_ROLLBACK_VALIDATED
10. EXTERNAL_TENANT_VALIDATED
11. CLIENT_READY_READ
12. CLIENT_READY_WRITE
```

Nothing advances to the next rung until the current one passes. The harness enforces this.

## Test coverage

- **Dialect torture**: 9 Oracle-specific SQL constructs (CONNECT BY, NVL2, DECODE, ROWNUM, MERGE, analytic functions) tested against DuckDB to catch silent behavioral differences
- **Permission matrix**: simulates grant/revoke scenarios across schemas to verify tenant isolation
- **Environment leak injection**: plants credentials in env vars and verifies the tool never surfaces them
- **Negative controls**: 12 tests that must fail (credential leak, privilege escalation, unauthorized prod publish, etc.)
- **Hostile schemas**: names with unicode, reserved words, max-length identifiers, special characters
- **Behavioral diffs**: Oracle-vs-DuckDB result comparison on identical queries

## Usage

```sh
# scan and classify a client corpus
practice scan ./clients/acme/
practice classify ./clients/acme/

# run full conformance certification
python -m harness.certify

# generate fixtures for a new tenant profile
practice generate --tenant healthcare_01
practice fixture --tenant healthcare_01
```

## Stack

- Python (harness, CLI, connectors)
- DuckDB (local Oracle simulator -- no license needed)
- Oracle SQLcl (live tenant operations)
- React (frontend UI kit)

## Client template

`clients/_template/` contains parameterized DDL, grants, and manifest files. Copy it, fill in the tenant parameters, and the practice CLI handles the rest.
