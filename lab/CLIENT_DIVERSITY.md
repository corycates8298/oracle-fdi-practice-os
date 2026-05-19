# Client Diversity — Design Intent

> "I see ur still using tables alithyas client use. not everyone has same structure." — YC, 2026-05-18

This is the core design principle of the FDI Practice OS scanner+classifier+generator. Every real-world FDI tenant has its own naming idioms, industry-specific tables, and structural quirks. The tool is built so that the **developer's prior exposure does not constrain what it can handle.**

## What the tool is NOT

- It is NOT a fixed catalog of "Alithya client tables we've seen."
- It is NOT a hardcoded mapping of healthcare-specific names.
- It is NOT industry-specific.

## What the tool IS

A three-layer adaptive identification system:

```
┌─────────────────────────────────────────────────────────────┐
│ Layer 1 — Static catalog (in baseline.py)                   │
│   ~25 KNOWN-SEEDED prefixes (DW_, FDI_, FAW_, HCDS_, ...)   │
│   ~25 KNOWN-CUSTOM prefixes (X_, WCV_, ROBUST_, ...)        │
│   Covers patterns shipped by Oracle + the most common       │
│   consultancy conventions.                                  │
│   Purpose: bootstrap. NOT a complete universe.              │
└────────────────────┬────────────────────────────────────────┘
                     │ ↓ everything unrecognized
┌────────────────────▼────────────────────────────────────────┐
│ Layer 2 — Corpus learner (learn_from_corpus)                │
│   Infers THIS tenant's conventions from THIS tenant's       │
│   scan, with no prior knowledge:                            │
│     - Prefix frequency  → discovers branded prefixes        │
│     - Table-role suffix → _F/_D/_DH/_STG/_HIST/_ARCH        │
│     - Identifier style  → screaming_snake / hungarian       │
│     - OBIA legacy       → W_* / WC_* carryover detection    │
│     - Versioned/dated   → _V2 / _20240101 lifecycle         │
│     - Lifecycle         → archive/backup/temp flags         │
│   Output: TenantProfile attached to every ScanReport.       │
└────────────────────┬────────────────────────────────────────┘
                     │ ↓ everything still ambiguous
┌────────────────────▼────────────────────────────────────────┐
│ Layer 3 — Claude classifier (with full TenantProfile        │
│           + column-level evidence in the prompt)            │
│   Adjudicates on:                                           │
│     - Column types + custom-column ratio                    │
│     - Domain coherence (does this look like a fact for the  │
│       dim cluster I just classified?)                       │
│     - Cross-table grouping (does this set form a            │
│       coherent customization unit?)                         │
│   Confidence-scored. Below 0.60, returns "leave human       │
│   to decide" rather than guessing.                          │
└─────────────────────────────────────────────────────────────┘
```

## Industries the fixture explicitly demonstrates

The dev fixture (`seed_oracle.sql`) creates tables across **9 distinct
industry / customization patterns** in a single OAX_USER schema, side
by side, so the tool's behavior on diverse clients is testable end-to-end:

| Industry / pattern | Sample tables | Notes |
|---|---|---|
| Oracle FDI baseline | `DW_GL_BALANCE_F`, `FDI_SUBJECT_AREAS`, `HCDS_STG_*` | Static catalog matches |
| OBIA legacy carryover | `W_PARTY_D`, `W_GL_BALANCE_F` | Many migrated customers still carry these |
| Healthcare (Alithya/Tenant Alpha) | `ROBUST_FACT_COSTCENTER`, `PRACTICE_EPIC_DICT`, `WCV_DW_*` | One example, NOT the universe |
| Healthcare (Alithya/Tenant Bravo) | `BRIDGED_FACT_*`, `EPBCS_PRCT_BASE`, `DW_PBCS_X_EPBCS_*` | Embedded-marker case |
| **Financial services** | `RISK_VAR_HISTORICAL_F`, `POSITION_DAILY_F`, `BASEL_CAPITAL_TIER1_F`, `COUNTERPARTY_D` | Bank / capital markets |
| **Insurance** | `POLICY_INFORCE_F`, `CLAIM_RESERVE_F`, `REINSURANCE_TREATY_D`, `UNDERWRITING_DECISION_F` | P&C / life carriers |
| **Retail** | `SKU_MASTER_D`, `STORE_OPERATIONS_F`, `MARKDOWN_OPTIMIZATION_F`, `LOYALTY_TRANSACTION_F` | E-commerce / brick-mortar |
| **Manufacturing** | `BOM_HEADER_D`, `ROUTING_OPERATION_D`, `MACHINE_DOWNTIME_F`, `PLANT_PRODUCTION_F` | Discrete manufacturing |
| **Higher education / public sector** | `STUDENT_ENROLLMENT_F`, `COURSE_OFFERING_D`, `GRANT_FUND_F`, `FACULTY_APPOINTMENT_D` | Universities + state/federal |
| ACME-branded | `ACME_*` (4 tables) | Generic branded-prefix demo |
| Z-shop minority | `Z_AUDIT_TRAIL`, `Z_CUSTOM_DIM_LOCATION` | Less common but real |
| Lifecycle artifacts | `*_ARCH`, `*_HIST`, `*_V2` | Must NOT be templated |

That's ~50 distinct tables across **9+ industry / customization patterns** in one fixture. Each one the corpus learner + classifier sees as customer-custom even though only ~2 of the 9 patterns appear in the static catalog.

## How to verify the tool handles a NEW industry not in this list

Suppose tomorrow you onboard a client in a vertical the fixture doesn't
cover (e.g. logistics with `SHIPMENT_*`, energy with `METER_READING_F`,
hospitality with `RESERVATION_*`). You do NOT need to update the static
catalog. Instead:

```bash
# 1. Scan the new tenant
practice scan --connector oracle --connect '...' --out /tmp/new-client.json

# 2. Inspect the TenantProfile (the corpus learner did its work)
python3 -c "import json; print(json.load(open('/tmp/new-client.json'))['tenant_profile'])"

# 3. Ask Claude to adjudicate the ambiguous ones
practice classify --scan /tmp/new-client.json --output-groupings /tmp/new-groupings.json

# 4. Generate a template from one of the groupings
practice generate --scan /tmp/new-client.json \
  --grouping-id shipment-route-analytics \
  --groupings-file /tmp/new-groupings.json \
  --output-root ./clients/_template/exports/
```

The output template carries the tenant's actual prefixes, naming style,
and grant pattern. The classifier's groupings are tagged with confidence
scores so a human can review before promotion.

## Where the static catalog WILL fall short

The catalog covers what's been verified. There are real customers who:

- **Use no consistent prefix at all** — every table named after its business
  domain (`POLICY_INFORCE`, `LOSS_RESERVE`, `PREMIUM_EARNED`). Corpus
  learner sees `_F`/`_D`/`_DH` suffix distribution + domain coherence
  via the classifier.
- **Use lowercase or quoted identifiers** (some shops, especially with
  SQL Server / Postgres migration origin). The `detect_identifier_style`
  helper flags this so the classifier knows.
- **Use Hungarian notation** (`tblCustomer`, `vwSales`). Flagged via
  `identifier_style: hungarian` in the TenantProfile.
- **Have multiple custom schemas, not just OAX_USER**. The scanner
  supports `--schema <name>` — run it once per schema and merge reports.
- **Embed customer markers mid-name** (e.g. Tenant Bravo's `DW_PBCS_X_EPBCS_*`).
  CUSTOMER_INFIX_MARKERS catches these.
- **Carry OBIA legacy** (`W_*` tables from pre-FDI Oracle BI Apps).
  Static catalog now flags these as seeded-legacy; corpus learner reports
  `has_legacy_obia: true`.

In every one of these cases, the *combination* of the three layers — not
any single one — handles it.

## What still requires human judgment

Even with full corpus + classifier, three things still need human review:

1. **First-time encounter with an industry vertical you've never seen.**
   The classifier's groupings will likely cluster by table-role suffix
   alone if the domain words are unfamiliar. A subject-matter expert
   should review before promoting any template past TENANT_READ_VALIDATED.

2. **Whether OBIA-legacy `W_*` carryover should be templated.** Default
   is NO (treat as seeded). Some customers have materially customized
   their W_* tables and need them captured — explicit opt-in required.

3. **Whether versioned tables (`_V2`, `_HIST`) reflect active state or
   migration debris.** The classifier flags them but cannot decide
   *which version is canonical* without business context.

These are documented in every generated template's manifest under
`provenance.tenant_profile.notes` so the reviewer has the same context
the tool had.

## How to extend the static catalog

If you encounter a pattern that occurs across multiple unrelated tenants
(not just one), it's worth adding to the static catalog so the corpus
learner doesn't have to re-discover it every time:

1. Edit `lab/scan/baseline.py` → `CUSTOMER_CUSTOM_PREFIXES` (or
   `ORACLE_SEEDED_TABLE_PREFIXES` if Oracle-shipped).
2. Annotate the entry with the source tenants where you observed it.
3. Add a test case to `tests/test_lab.py` proving classification works.
4. Document in this file under "Industries the fixture explicitly
   demonstrates."

Do NOT add patterns that occurred in a single tenant — keep the catalog
honest. The corpus learner is the correct mechanism for tenant-specific
conventions.
