"""classifier.py — Claude-powered ambiguity resolution for the scan report.

The heuristic baseline classifier handles 90%+ cases via FDI naming
conventions. For the rest — tables whose names don't match an obvious
pattern (e.g., one-off acronyms like `TENANT_ALPHA_COC` or `EPBCS_PRCT_GSW`) —
we ask Claude to classify based on:
  - the table name
  - its columns + types
  - any X_ custom columns inside it
  - the surrounding schema context

Output: an updated ScanReport with all ambiguous tables resolved + a list
of suggested template groupings (e.g., 'these 5 tables form one cohesive
custom extension that should ship together as practice-epic-cost-center').
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from typing import Any

try:
    import anthropic
    HAS_ANTHROPIC = True
except ImportError:
    HAS_ANTHROPIC = False

from .scanner import ScanReport

log = logging.getLogger(__name__)


CLASSIFIER_MODEL = "claude-haiku-4-5-20251001"


SYSTEM_PROMPT = """You are an Oracle Fusion Data Integrator (FDI) tenant analyst.

Note: "FDI" here = Oracle FUSION DATA INTEGRATOR. Not Fusion Data Intelligence,
not Fusion AI Data Platform.

# Your job

Classify each ambiguous database object as either Oracle-seeded (part of the
shipped FDI baseline) or customer-custom (a customization that should be
templated for re-deployment). Then propose template groupings — bundles of
related custom objects that ship together as one cohesive unit.

# Critical: every tenant is different

You are NOT classifying against a global catalog. You are classifying for
ONE specific tenant whose naming conventions you will be told about. Real
FDI customers I've seen include:

  - Tenant Alpha: `ROBUST_FACT_*`, `PRACTICE_EPIC_DICT`, `WCV_DW_*`,
    `FAKE_FACT_*` (test), `EPBCS_PRCT*` (views)
  - Tenant Bravo 807 (Alithya internal sandbox): `BRIDGED_FACT_*`, `WCV_DW_*_DH`,
    `COST_CENTER_DH` (no prefix), `DW_PBCS_X_EPBCS_*` (Oracle-seeded
    prefix DW_PBCS_ with customer X_EPBCS marker EMBEDDED mid-name)
  - Generic Alithya: `X_*`, `XREF_*`, `ROBUST_*`, `BRIDGED_*`
  - Other shops: `Z_*`, `C_*`, `CUST_*`, `EXT_*`, `<COMPANY>_*` (branded),
    or no prefix at all (just business-domain names like `COST_CENTER_MASTER`)

# Decision signals (in priority order)

1. The TenantProfile attached below — these are conventions actually present
   in THIS tenant. Trust the profile's inferred prefixes more than the
   generic catalog when they disagree.

2. Embedded customer markers in mid-name — `_X_`, `_BRIDGED_`, `_XREF_`,
   `_ROBUST_` inside a name suggest customization even if the leftmost
   prefix looks seeded (e.g. `DW_PBCS_X_EPBCS_*` is Oracle's DW_PBCS_
   module extended by a customer's X_EPBCS work).

3. Column patterns — if a table has columns that start with `X_`, `C_`,
   `CUST_`, `EXT_`, or `Z_`, those are customer extensions. The table
   itself may be customer-custom OR a seeded table extended with custom
   columns. Look at the ratio of custom-to-seeded columns.

4. Row counts and table structure — sandbox/demo data (FAKE_*, DEMO_*,
   TEMP_*, TEST_*) should be classified as customer-custom but flagged
   in the rationale so it's never templated for client deploy.

5. Domain coherence — names that share a business domain (e.g.,
   COST_CENTER + HIERARCHY + FACT, or PROVIDER + PAYOR + ENCOUNTER) are
   likely one cohesive customization that ships as one template.

# Output format

Output ONLY valid JSON with this exact shape:

{
  "classifications": {
    "TABLE_NAME_1": "customer-custom",
    "TABLE_NAME_2": "oracle-seeded",
    ...
  },
  "template_groupings": [
    {
      "suggested_id": "practice-epic-cost-center",
      "tables": ["COST_CENTER_MASTER", "HIERARCHY_RELATIONSHIPS", "ROBUST_FACT_COSTCENTER"],
      "confidence": 0.92,
      "rationale": "These three share COST_CENTER/HIERARCHY naming and form a closure-table dim pattern coherent with the tenant's PRACTICE_EPIC vertical.",
      "do_not_template": false
    }
  ],
  "tenant_observations": [
    "This tenant uses ROBUST_ as its custom-fact prefix and PRACTICE_ as its dim prefix.",
    "FAKE_* is test fixture — flagged do_not_template:true on any grouping containing it."
  ]
}

Set `do_not_template: true` on any grouping whose tables include test
fixtures, demo data, or sandbox-only artifacts.

Confidence guidance: only emit groupings with confidence ≥ 0.6. Below
that, leave the tables ungrouped so a human can decide.
"""


@dataclass
class ClassifyResult:
    classifications: dict[str, str] = field(default_factory=dict)
    template_groupings: list[dict] = field(default_factory=list)
    model_used: str = ""
    input_tokens: int = 0
    output_tokens: int = 0


def classify_ambiguous(report: ScanReport, model: str = CLASSIFIER_MODEL) -> ClassifyResult:
    """For every ambiguous table in the report, ask Claude to classify it.
    Also asks for template groupings across customer-custom tables."""
    ambiguous = report.ambiguous_tables()
    custom = report.customer_custom_tables()

    if not ambiguous and not custom:
        return ClassifyResult()

    if not HAS_ANTHROPIC:
        log.warning("anthropic package not installed — skipping LLM classification")
        return ClassifyResult()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        log.warning("ANTHROPIC_API_KEY not set — skipping LLM classification")
        return ClassifyResult()

    client = anthropic.Anthropic()

    # Build a compact context document
    object_blocks = []
    for t in ambiguous + custom:
        col_summary = ", ".join(f"{c.name}:{c.data_type}" for c in t.columns[:8])
        if len(t.columns) > 8:
            col_summary += f", ... ({len(t.columns) - 8} more)"
        x_cols = [c.name for c in t.columns if c.is_custom_x_prefix]
        object_blocks.append(
            f"- {t.name} ({t.kind}, {t.row_count_estimate} rows)\n"
            f"  columns: {col_summary}\n"
            + (f"  X_ custom columns: {x_cols}\n" if x_cols else "")
        )

    # TenantProfile context — inferred from the corpus by the scanner.
    profile = report.tenant_profile or {}
    profile_block = ""
    if profile:
        profile_block = f"""
TenantProfile (inferred from this tenant's corpus — TRUST THIS over the generic catalog):
  Schema owner:           {profile.get('schema_owner_guess', '?')}
  Customization density:  {profile.get('customization_density', 0):.1%}
  Identifier style:       {profile.get('identifier_style', 'screaming_snake')}
  Has legacy OBIA tables: {profile.get('has_legacy_obia', False)}  (W_* warehouse carryover)
  Table role distribution (from suffix detection): {profile.get('table_role_distribution', {})}
  Versioned artifacts:    {profile.get('versioned_artifacts') or '(none)'}
  Lifecycle artifacts (must NOT be templated): {profile.get('lifecycle_artifacts') or '(none)'}
  Inferred custom prefixes:  {profile.get('inferred_custom_prefixes') or '(none detected)'}
  Inferred seeded prefixes:  {profile.get('inferred_seeded_prefixes') or '(none detected)'}
  Custom roles present:      {profile.get('custom_role_patterns') or '(none detected)'}
  Notes:
{chr(10).join('    - ' + n for n in profile.get('notes', [])) or '    (none)'}

GROUPING GUIDANCE:
  - Group by DOMAIN COHERENCE, not just by prefix. A cluster of tables that
    share a business domain (e.g. policy/claim/reinsurance/underwriting → insurance;
    sku/store/markdown/loyalty → retail; bom/routing/machine/plant → manufacturing;
    student/course/grant/faculty → higher-ed; risk/position/basel/counterparty → financial)
    is a coherent grouping even if they don't share a prefix.
  - Cover EVERY customer-custom + ambiguous table in at least one grouping. Use
    confidence to convey uncertainty rather than omitting tables.
  - Lifecycle artifacts (archive/backup/temp/_HIST/_V<n>) get their own grouping
    with do_not_template:true so they're tracked but never deployed.
"""

    sim_warning = ""
    if report.is_simulator:
        sim_warning = """
⚠️  SIMULATOR SCAN — this report was produced by DuckDB, not a real Oracle tenant.
   - No grants/roles/sequences/triggers/packages/MVs/synonyms were captured.
   - DDL is portable-approximation, not DBMS_METADATA output.
   - Classifications here are for development only. Re-scan against real
     Oracle before promoting any template above SIM_ONLY.
"""

    user_text = f"""Connector: {report.connector_label}
Schema: {report.schema}
Validation level: {report.validation_level}
Total tables: {report.stats.n_tables_total} (seeded={report.stats.n_tables_seeded}, custom={report.stats.n_tables_custom}, ambiguous={report.stats.n_tables_ambiguous})
{sim_warning}{profile_block}
Connector gaps (surfaces NOT captured by this scan):
{chr(10).join('  - ' + g for g in report.connector_gaps) or '  (none reported)'}

Objects to classify (ambiguous) + customer-custom for grouping:
{chr(10).join(object_blocks)}
"""

    resp = client.messages.create(
        model=model,
        # Diverse tenants with many customer-custom tables produce large
        # grouping responses. 8192 gives headroom for ~15-20 groupings with
        # rationale text each before truncation.
        max_tokens=8192,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_text}],
    )
    raw = resp.content[0].text if resp.content else "{}"

    # Strip code fences
    import re
    if "```" in raw:
        m = re.search(r"```(?:json)?\s*(.+?)\s*```", raw, re.DOTALL)
        if m:
            raw = m.group(1)

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        log.warning(f"Could not parse classifier response as JSON: {e}; raw: {raw[:300]}")
        data = {"classifications": {}, "template_groupings": []}

    return ClassifyResult(
        classifications=data.get("classifications", {}) or {},
        template_groupings=data.get("template_groupings", []) or [],
        model_used=model,
        input_tokens=resp.usage.input_tokens if resp.usage else 0,
        output_tokens=resp.usage.output_tokens if resp.usage else 0,
    )


def apply_classifications(report: ScanReport, result: ClassifyResult) -> ScanReport:
    """Mutates the report's classifications with the LLM-resolved values.
    Also recomputes stats."""
    for name, label in result.classifications.items():
        if label in ("customer-custom", "oracle-seeded", "ambiguous"):
            report.classifications[name] = label

    # Recompute stats
    tables_by_class = {"customer-custom": 0, "oracle-seeded": 0, "ambiguous": 0}
    for t in report.tables:
        if t.kind == "TABLE":
            c = report.classifications.get(t.name, "ambiguous")
            tables_by_class[c] = tables_by_class.get(c, 0) + 1
    report.stats.n_tables_custom = tables_by_class["customer-custom"]
    report.stats.n_tables_seeded = tables_by_class["oracle-seeded"]
    report.stats.n_tables_ambiguous = tables_by_class["ambiguous"]
    report.compute_self_hash()
    return report
