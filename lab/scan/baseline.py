"""baseline.py — Oracle FDI seeded-object pattern recognizer.

When you scan a customer tenant, the result contains BOTH Oracle's
shipped FDI baseline AND the customer's deltas. To package customizations
as a template, we need to separate the two.

Real FDI tenants vary widely. No single naming convention covers every
client. This module ships with two layers:

  1. A STATIC catalog of patterns I've personally verified across known
     tenants (Tenant Alpha family, Tenant Bravo 807, Hugh's healthcare practice work,
     and what Oracle ships out-of-box). Each entry below is annotated with
     where I saw it so future maintainers can audit.

  2. A CORPUS LEARNER (`learn_from_corpus`) that, given an actual scan,
     infers the *tenant's* idiosyncratic custom prefixes. This is what
     handles clients who use `ACME_*`, `Z_*`, `CUST_*`, or unbranded
     names that no static catalog can predict. The learner produces a
     `TenantProfile` that gets attached to the ScanReport and consumed by
     the Claude classifier as additional context.

Anything still ambiguous after both layers is passed to Claude (see
`classifier.py`) with full column context for final adjudication.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Iterable


# ─── Oracle/FDI seeded patterns ────────────────────────────────────
# Source notes:
#   DW_*       — Oracle FDI data warehouse facts/dims (DW_GL_BALANCE_F, DW_*_D, DW_*_DH)
#                Verified on Tenant Alpha OAX_USER + Tenant Bravo 807.
#   FAW_*      — Legacy Fusion Analytics Warehouse names (pre-FDI rebrand)
#   FDI_*      — FDI control plane (FDI_SUBJECT_AREAS, FDI_AUDIT_LOG)
#   FUSION_*   — Fusion baseline
#   HCDS_*     — Healthcare Data Services (FDI healthcare module)
#   OAX_*      — Oracle Analytics Extension namespace (some seeded admin)
#   OAC_*      — OAC system tables (OAC_SESSION_LOG etc.)
#   PCM_*      — Profitability & Cost Management baseline
#   OFA_*      — Oracle Financial Analytics
#   OBIA_*     — Oracle BI Applications (legacy)
#   WSC_*      — WSC seeded warehouse
#   ORA_*      — Generic Oracle-shipped artifacts
#   SYS_*/SYSTEM_* — Oracle catalog (almost always seeded)
#   GG$/MV$/AQ$/AUD$/LOGMNR* — Oracle infrastructure
#   APEX_*     — APEX runtime
#   DBA_/ALL_/USER_/V$/X$/CDB_ — dictionary views (never customer)
#
# IMPORTANT: this catalog is *necessary but not sufficient*. The corpus
# learner below catches per-tenant prefixes the static list can't.
ORACLE_SEEDED_TABLE_PREFIXES: tuple[str, ...] = (
    "DW_",
    "FAW_",
    "FDI_",
    "FUSION_",
    "HCDS_",
    "HCDS_STG_",
    "OAC_",
    "OAX_DEFAULT_",
    "OBIA_",
    "OFA_",
    "ORA_",
    "PCM_",
    "WSC_",
    # OBIA legacy (Oracle BI Applications) — pre-FDI warehouse layer.
    # Many enterprise customers carry W_*_F / W_*_D from their OBIA past
    # even after migrating to FDI. Treat as "seeded but legacy" so the
    # generator skips them by default but the classifier can flag them
    # if a customer has materially customized them.
    "W_",
    "WC_",          # OBIA customer-extension warehouse
    "WI_",          # OBIA intermediate/staging
    "WLS_",         # OBIA workforce-management
    "WT_",          # OBIA temp
    # Oracle infra / catalog — should never be classified as customer
    "APEX_",
    "AQ$_",
    "AUD$",
    "DBA_",
    "ALL_",
    "USER_",
    "CDB_",
    "GG$_",
    "LOGMNR",
    "MV$",
    "SYS_",
    "SYSTEM_",
    "V$",
    "X$",
)

# Generic Oracle infix tokens that suggest a seeded module even when the
# leftmost prefix is something else (e.g. DW_PBCS_X_EPBCS_*: DW_ is seeded,
# the X_ in the middle is the customer-customization marker).
ORACLE_SEEDED_INFIX_TOKENS: tuple[str, ...] = (
    # ChatGPT 2026-05-18: narrowed to Oracle module acronyms only. Removed
    # `_PROC_`, `_PROJ_`, `_REVENUE_`, `_INV_` because they're common English
    # words that false-flag legitimate customer extensions like
    # EXT_REVENUE_OVERRIDE. The wrapped-seeded detector pads the tail with a
    # leading underscore before substring matching, so each token here MUST
    # be a tight acronym whose appearance between underscores is unambiguously
    # an Oracle module reference.
    "_PBCS_",      # Hyperion Planning baseline tables (Oracle product acronym)
    "_EPBCS_",     # Enterprise Planning baseline (Oracle product acronym)
    "_HCM_",       # Human Capital Management
    "_GL_",        # General Ledger
    "_AP_",        # Accounts Payable
    "_AR_",        # Accounts Receivable
    "_FA_",        # Fixed Assets / Financials Analytics (Oracle module)
    "_SCM_",       # Supply Chain Management
)

# ─── Customer-custom catalog ───────────────────────────────────────
# Verified across Alithya engagements. Annotated by where I saw each.
#   X_*       — Alithya/customer X-prefix STANDARD (Cory's project-wide convention)
#               also appears as INFIX marker inside seeded names: DW_PBCS_X_EPBCS_*
#   WCV_*     — Wide-Column-View customer extensions (Tenant Bravo 807: WCV_DW_COST_CENTER_DH)
#   EPBCS_*   — Healthcare EPBCS extracts (Hugh's pattern, Tenant Alpha + Tenant Bravo)
#   BRIDGED_* — Customer-built bridged facts (Tenant Bravo: BRIDGED_FACT_COSTCENTER)
#   PRACTICE_*— Healthcare practice-specific (Tenant Bravo: PRACTICE_EPIC_DICT)
#   ROBUST_*  — Cory's ROBUST_ pattern (Tenant Alpha robust facts)
#   TENANT_ALPHA_*  — Tenant Alpha branding
#   FAKE_*    — Test/sandbox harness (Tenant Alpha + Tenant Bravo both have FAKE_FACT_*)
#   PR_*      — Practice EPIC member codes (PR_GSW_*)
#   XREF_*    — Cross-reference tables (common customer pattern)
#   STG_*     — Customer staging (when NOT HCDS_STG_)
#   EXT_*     — Generic "extension" prefix
#   CUST_*    — Generic "customer" prefix
#   C_*       — Generic "custom" prefix
#   Z_*       — Some shops use Z_ for "extra"
#   TEMP_*    — Customer temp work (should rarely be templated)
#   DEMO_*    — Demo data (rarely templated)
CUSTOMER_CUSTOM_PREFIXES: tuple[str, ...] = (
    # Prefixes verified across MULTIPLE customer engagements as customer-custom.
    # Anything more generic (PRC_, PROD_, RPT_, BR_, DIM_, FACT_) goes through
    # the corpus learner + Claude classifier where context disambiguates,
    # rather than being a Layer-1 false-positive hazard.
    "X_",
    "WCV_",
    "EPBCS_",
    "BRIDGED_",
    "BRIDGED_F",
    "ROBUST_",
    "PRACTICE_",
    "TENANT_ALPHA_",
    "XREF_",
    "CUST_",
    "EXT_",
    "FAKE_",
    "TEMP_",
    "DEMO_",
    # Removed (Layer 1 false-positive hazards — handled at Layer 2+):
    #   PRC_, PROD_, RPT_, BR_, DIM_, FACT_, PR_
)

# Tokens that, when found embedded mid-name, strongly suggest customization
# even if the outer prefix looks seeded. Example: DW_PBCS_X_EPBCS_PRACTICE_HIERARCHY
# is "Oracle's DW PBCS table extended by customer's X_EPBCS work".
CUSTOMER_INFIX_MARKERS: tuple[str, ...] = (
    "_X_",
    "_XREF_",
    "_BRIDGED_",
    "_ROBUST_",
    "_FAKE_",
    "_CUST_",
    "_EXT_",
)

# OAX$ role pattern (Oracle Analytics extension roles — these are customer-managed
# even though they start with "OAX"). E.g. OAX$OAC, OAX$DC, OAX$DW, OAX$INFRA,
# OAX$SECURITY.
OAX_ROLE_PATTERN = re.compile(r"^OAX\$[A-Z_]+$")

# Some shops use OAX_<word> (underscore not $). Catch that too.
OAX_ROLE_ALT_PATTERN = re.compile(r"^OAX_(?:OAC|DC|DW|INFRA|SECURITY|ADMIN)$")

# Standard Oracle-managed roles (not customer-controlled)
ORACLE_MANAGED_ROLES = frozenset({
    "CONNECT", "RESOURCE", "DBA", "PUBLIC",
    "ADMIN", "AUDIT_VIEWER", "DV_OWNER", "DV_ADMIN",
    "SELECT_CATALOG_ROLE", "EXECUTE_CATALOG_ROLE",
    "EXP_FULL_DATABASE", "IMP_FULL_DATABASE",
    "OEM_MONITOR", "OEM_ADVISOR",
    "SCHEDULER_ADMIN",
    "AQ_ADMINISTRATOR_ROLE", "AQ_USER_ROLE",
})

# Customer-custom column prefixes inside ANY table (incl. seeded).
# X_ is the canonical Alithya convention; the others are common in the wild.
CUSTOMER_CUSTOM_COLUMN_PREFIXES: tuple[str, ...] = (
    "X_",
    "C_",
    "CUST_",
    "EXT_",
    "Z_",
)


# ─── Low-level predicates ───────────────────────────────────────────

def _starts_with_any(name: str, prefixes: Iterable[str]) -> bool:
    return any(name.startswith(p) for p in prefixes)


def _contains_any(name: str, tokens: Iterable[str]) -> bool:
    return any(tok in name for tok in tokens)


def is_oracle_seeded_object(name: str) -> bool:
    """True if the object name matches an Oracle/FDI seeded pattern.

    Customer-custom markers take precedence both at the leftmost position
    AND when embedded as infix tokens (e.g. DW_..._X_... is customer-extended,
    not pristine seeded)."""
    upper = name.upper()
    # Customer overrides take precedence
    if _starts_with_any(upper, CUSTOMER_CUSTOM_PREFIXES):
        return False
    if _contains_any(upper, CUSTOMER_INFIX_MARKERS):
        return False
    return _starts_with_any(upper, ORACLE_SEEDED_TABLE_PREFIXES)


def is_customer_custom_object(name: str) -> bool:
    """True if the object name matches a customer-custom pattern.

    Returns True for BOTH leftmost-prefix matches AND embedded customer
    markers inside otherwise seeded-looking names."""
    upper = name.upper()
    if _starts_with_any(upper, CUSTOMER_CUSTOM_PREFIXES):
        return True
    if _contains_any(upper, CUSTOMER_INFIX_MARKERS):
        return True
    return False


def is_oracle_seeded_role(role_name: str) -> bool:
    """True if the role is Oracle-managed (not customer-managed OAX$ pattern)."""
    return role_name.upper() in ORACLE_MANAGED_ROLES


def is_fdi_oax_role(role_name: str) -> bool:
    """True if this looks like an Alithya/FDI OAX$* or OAX_* role
    (customer-managed analytics role, even though the prefix is "OAX")."""
    upper = role_name.upper()
    return bool(OAX_ROLE_PATTERN.match(upper) or OAX_ROLE_ALT_PATTERN.match(upper))


def is_customer_custom_column(column_name: str) -> bool:
    """True if a column inside ANY table looks customer-added.

    Defaults to X_ (Cory's convention) but also catches C_*/CUST_*/EXT_*/Z_*
    which different shops use."""
    upper = column_name.upper()
    return _starts_with_any(upper, CUSTOMER_CUSTOM_COLUMN_PREFIXES)


def classify_object(name: str) -> str:
    """Coarse static classification: 'customer-custom', 'oracle-seeded', or 'ambiguous'.

    Anything ambiguous goes to the corpus learner first, and if still
    unresolved, to the Claude classifier with full column context."""
    if is_customer_custom_object(name):
        return "customer-custom"
    if is_oracle_seeded_object(name):
        return "oracle-seeded"
    return "ambiguous"


def _tail_has_seeded_infix(tail: str) -> bool:
    """Token-boundary safe check (ChatGPT 2026-05-18 strengthening).

    ORACLE_SEEDED_INFIX_TOKENS are already underscore-wrapped (`_GL_`, `_AP_`,
    `_HCM_`, ...). Substring matching against the unmodified tail is already
    safe in the middle — `GLACIER_REVENUE` does NOT contain `_GL_`, and
    `HCMARKETING_SEGMENT` does NOT contain `_HCM_`.

    There IS a gap at the start of tail: `GL_BALANCE_F` doesn't contain `_GL_`
    because there's no leading underscore. We close it by virtually padding
    the tail with a leading underscore before the substring check.

    Examples (after a customer prefix has been stripped):
      tail='GL_BALANCE_F'          → padded='_GL_BALANCE_F'  → '_GL_' match ✓
      tail='GLACIER_REVENUE'       → padded='_GLACIER_REVENUE' → no match ✓
      tail='APEX_USAGE'            → padded='_APEX_USAGE' → no match
                                        (APEX_ is caught upstream as a prefix)
      tail='HCMARKETING_SEGMENT'   → padded='_HCMARKETING_SEGMENT' → no match ✓
    """
    padded = "_" + tail
    return _contains_any(padded, ORACLE_SEEDED_INFIX_TOKENS)


def looks_like_wrapped_seeded(name: str) -> bool:
    """True if a customer-prefix wraps an Oracle-seeded core.

    ChatGPT negative-control: a customer can rename `DW_GL_BALANCE_F` to
    `CUST_DW_GL_BALANCE_F` and the static prefix check will happily classify
    it as 'customer-custom'. But the GL_ data and grain are still Oracle's —
    auto-parameterizing it as a clean customer artifact would bake an
    Oracle-shaped table into a 'custom' deploy.

    Signal: customer prefix + recognizable Oracle-seeded prefix OR
    Oracle-seeded infix appearing AFTER the customer prefix is stripped.

    Returns True when the disguise is detectable. **Caller routes True to
    MANUAL_REVIEW** — NOT to oracle_seeded auto-classification — because the
    wrapped table could be a real Oracle clone, a custom wrapper around
    seeded structure, an extract, or a custom table with unfortunate naming.
    The shape is suspicious enough to escalate, not confident enough to
    auto-decide. See `classify_wrapped_seeded()` for the recommended caller
    contract.
    """
    upper = name.upper()
    if not _starts_with_any(upper, CUSTOMER_CUSTOM_PREFIXES):
        return False
    # Strip the leading customer prefix and check what's left
    for cust in CUSTOMER_CUSTOM_PREFIXES:
        if upper.startswith(cust):
            tail = upper[len(cust):]
            # Tail looks like an Oracle-seeded table name on its own?
            if _starts_with_any(tail, ORACLE_SEEDED_TABLE_PREFIXES):
                return True
            # Or tail carries an Oracle-seeded infix? Token-boundary safe
            # via leading-underscore pad — see _tail_has_seeded_infix docstring.
            if _tail_has_seeded_infix(tail):
                return True
            break
    return False


# Classification outcome for wrapped-seeded names. NOT an auto-decide —
# the contract is "this is suspicious, hand it to manual review with the
# evidence." ChatGPT 2026-05-18 explicit ruling.
def classify_wrapped_seeded(name: str) -> dict | None:
    """If the name is a wrapped-seeded disguise, return a structured
    classification record routing it to MANUAL_REVIEW. Else None.

    The returned dict is the contract for downstream parameterizers — any
    caller that auto-classifies a wrapped-seeded name as oracle_seeded or
    customer_custom is violating the policy."""
    if not looks_like_wrapped_seeded(name):
        return None
    return {
        "origin": "suspicious_wrapped_seeded",
        "deployability": "MANUAL_REVIEW",
        "risk": ("possible Oracle-seeded clone hidden behind a customer "
                 "prefix — review before parameterizing"),
        "name": name,
    }


# ─── Corpus learner ─────────────────────────────────────────────────
# Infers a TENANT'S idiosyncratic prefixes by looking at the entire scan.
# Catches things like ACME_*, Z_*, branded-vertical prefixes the static
# catalog doesn't know about.

@dataclass
class TenantProfile:
    """What we learned about THIS specific tenant from its corpus.

    Attached to ScanReport and fed into the Claude classifier prompt as
    additional context. Lets the classifier reason about *this* tenant's
    conventions rather than guessing from a generic catalog."""
    inferred_custom_prefixes: list[str] = field(default_factory=list)
    """Per-tenant prefixes that look customer-custom by frequency + structure."""
    inferred_seeded_prefixes: list[str] = field(default_factory=list)
    """Per-tenant prefixes that look Oracle-seeded by mass + uniformity."""
    schema_owner_guess: str = ""
    """Best-effort guess at the customer's schema owner (e.g. OAX_USER, CUSTSCH)."""
    custom_role_patterns: list[str] = field(default_factory=list)
    """OAX$* and other custom roles actually present in the tenant."""
    customization_density: float = 0.0
    """Ratio of custom objects to total — proxy for engagement size."""
    table_role_distribution: dict[str, int] = field(default_factory=dict)
    """Count of tables by detected role (fact / dim / hierarchy / staging / etc).
    Tells the classifier: 'this tenant has 12 facts, 8 dims, 3 staging' — useful
    for guessing groupings."""
    identifier_style: str = "screaming_snake"
    """Dominant identifier style: screaming_snake | hungarian | pascal | snake | mixed.
    A 'hungarian' tenant suggests a SQL Server migration origin; templates
    generated should preserve the style."""
    has_legacy_obia: bool = False
    """True if the tenant carries W_*_F / W_*_D OBIA-legacy warehouse tables.
    These were part of Oracle BI Applications (pre-FDI) and many enterprises
    still have them post-migration. Generator skips these by default unless
    customer has materially customized."""
    versioned_artifacts: list[str] = field(default_factory=list)
    """Tables ending in _V1, _V2, _20240101, _2024_Q1 — signals active
    versioning lifecycle that the templater must respect."""
    lifecycle_artifacts: list[str] = field(default_factory=list)
    """Tables flagged as archive/backup/temp/deprecated — must NOT be templated."""
    notes: list[str] = field(default_factory=list)
    """Free-text observations the classifier can use."""


def learn_from_corpus(
    table_names: list[str],
    role_names: list[str] | None = None,
    schema_owner: str | None = None,
    min_prefix_support: int = 2,
) -> TenantProfile:
    """Infer this tenant's naming conventions from the scan corpus itself.

    `min_prefix_support`: how many tables must share a prefix before we
    count it as a "convention" (default 2 — even pairs matter for small
    engagements). Tune up for noisier tenants."""
    profile = TenantProfile(schema_owner_guess=schema_owner or "")

    # 1. Pull every TOKEN_ prefix (anything before the first underscore)
    prefix_counts: Counter[str] = Counter()
    for name in table_names:
        upper = name.upper()
        if "_" in upper:
            prefix = upper.split("_", 1)[0] + "_"
        else:
            prefix = upper + "_"
        prefix_counts[prefix] += 1

    # 2. Classify each prefix against the static catalog + heuristic
    known_seeded = set(ORACLE_SEEDED_TABLE_PREFIXES)
    known_custom = set(CUSTOMER_CUSTOM_PREFIXES)
    for prefix, count in prefix_counts.most_common():
        if count < min_prefix_support:
            continue
        if prefix in known_seeded:
            profile.inferred_seeded_prefixes.append(f"{prefix} ({count} tables)")
        elif prefix in known_custom:
            profile.inferred_custom_prefixes.append(f"{prefix} ({count} tables)")
        else:
            # Unknown prefix — classify by structural signals:
            #   - Very large groups (>30 tables sharing prefix) usually = seeded module
            #   - Small-to-medium groups (2-30) usually = customer extension
            #   - Single tables = noise
            if count >= 30:
                profile.inferred_seeded_prefixes.append(f"{prefix} ({count} tables, inferred-seeded by mass)")
                profile.notes.append(
                    f"Prefix '{prefix}' appears on {count} tables — likely a seeded module not in static catalog. "
                    "Verify via DBA_TAB_PRIVS + DBMS_METADATA before committing to a template."
                )
            else:
                profile.inferred_custom_prefixes.append(f"{prefix} ({count} tables, inferred-custom)")
                profile.notes.append(
                    f"Prefix '{prefix}' appears on {count} tables — likely customer-custom. "
                    "Confirm with Claude classifier (column inspection)."
                )

    # 3. Customization density
    total = sum(prefix_counts.values()) or 1
    custom_count = sum(
        count for prefix, count in prefix_counts.items()
        if prefix in known_custom or (
            prefix not in known_seeded
            and count < 30
            and count >= min_prefix_support
        )
    )
    profile.customization_density = round(custom_count / total, 3)

    # 4. Role patterns
    if role_names:
        for role in role_names:
            if is_fdi_oax_role(role) and role.upper() not in profile.custom_role_patterns:
                profile.custom_role_patterns.append(role.upper())

    # 5. Table-role distribution (fact / dim / hierarchy / staging / etc).
    role_counts: Counter[str] = Counter()
    for name in table_names:
        role_counts[detect_table_role(name)] += 1
    profile.table_role_distribution = dict(role_counts)

    # 6. Versioned + lifecycle artifacts
    for name in table_names:
        kind, val = detect_versioning(name)
        if kind != "none":
            profile.versioned_artifacts.append(f"{name} ({kind}: {val})")
        if looks_like_lifecycle_artifact(name):
            profile.lifecycle_artifacts.append(f"{name} ({detect_table_role(name)})")

    # 7. Identifier-style detection — pick the dominant style
    style_counts: Counter[str] = Counter(detect_identifier_style(n) for n in table_names)
    if style_counts:
        profile.identifier_style = style_counts.most_common(1)[0][0]
        if style_counts.get("hungarian", 0) > 0:
            profile.notes.append(
                f"Tenant uses Hungarian-style identifiers ({style_counts['hungarian']} tables) — "
                "likely SQL Server migration origin. Generator should preserve this convention."
            )

    # 8. OBIA legacy detection
    profile.has_legacy_obia = any(
        upper.startswith(("W_", "WC_", "WI_", "WLS_", "WT_"))
        for upper in (n.upper() for n in table_names)
    )
    if profile.has_legacy_obia:
        profile.notes.append(
            "Tenant carries OBIA-legacy W_* warehouse tables (Oracle BI Applications). "
            "Generator skips these by default — they are typically vendor-shipped, not customer-custom. "
            "Manually opt-in any specific W_* table that has material customization."
        )

    if profile.lifecycle_artifacts:
        profile.notes.append(
            f"{len(profile.lifecycle_artifacts)} lifecycle artifacts detected "
            "(archive/backup/temp/deprecated) — these must NOT be included in any template."
        )

    return profile


def looks_like_test_fixture(name: str) -> bool:
    """Detect demo/test/sandbox tables that should NEVER be templated for client deploy.

    These are common in dev tenants and would poison a production template
    if accidentally included."""
    upper = name.upper()
    return any(upper.startswith(p) for p in ("FAKE_", "DEMO_", "TEMP_", "TEST_", "SCRATCH_", "TMP_"))


# ─── Table-role detection (suffix patterns) ─────────────────────────
# These tell you the table's ROLE (fact, dim, hierarchy, staging…) which is
# orthogonal to seeded-vs-custom. A table can be customer-custom AND a fact,
# or seeded AND a dim. The generator uses role to order DDL emission
# (dims before facts), the classifier uses it for grouping logic.

TABLE_ROLE_SUFFIXES: dict[str, str] = {
    # Dimensional modeling
    "_F": "fact",
    "_FACT": "fact",
    "_FACTS": "fact",
    "_D": "dim",
    "_DIM": "dim",
    "_DH": "hierarchy",            # closure tables (Oracle FDI convention)
    "_HIER": "hierarchy",
    "_HIERARCHY": "hierarchy",
    "_DIM_HIST": "scd2",           # SCD type 2 history
    "_HIST": "scd2",
    "_HISTORY": "scd2",
    # ETL/ELT layers
    "_STG": "staging",
    "_STAGE": "staging",
    "_STAGING": "staging",
    "_SRC": "source",
    "_SOURCE": "source",
    "_RAW": "raw",
    "_LANDING": "landing",
    # Materialized / views
    "_MV": "materialized_view",
    "_VW": "view",
    "_VIEW": "view",
    "_BV": "business_view",        # OBIA business view
    "_BMM": "business_model",      # OBIA business model
    # Lifecycle
    "_ARCH": "archive",
    "_ARCHIVE": "archive",
    "_BKUP": "backup",
    "_BACKUP": "backup",
    "_OLD": "deprecated",
    "_TEMP": "temp",
    "_TMP": "temp",
    # Bridge / cross-reference
    "_BR": "bridge",
    "_BRIDGE": "bridge",
    "_XREF": "xref",
    "_MAP": "mapping",
    "_MAPPING": "mapping",
}


def detect_table_role(name: str) -> str:
    """Identify a table's structural role (fact/dim/staging/etc).

    Layered detection:
      1. CONFLICT check — name contains contradictory role tokens (FACT and
         DIM, FACT and BRIDGE, ARCHIVE and CURRENT) → role='conflict' so
         the classifier escalates to MANUAL_REVIEW (cannot trust the name).
      2. SUFFIX match (canonical: _F = fact, _D = dim, _DH = hierarchy)
      3. PREFIX match (FACT_X, DIM_X, BRIDGE_X — name starts with role word)
      4. INFIX / TOKEN match (HIERARCHY anywhere in name → hierarchy)

    Returns 'fact', 'dim', 'hierarchy', 'staging', 'view', 'archive', 'bridge',
    'xref', 'conflict', or 'unknown'.
    """
    upper = name.upper()
    tokens = upper.split("_")
    role_tokens = {tok for tok in tokens if tok in _ROLE_TOKEN_MAP}
    distinct_roles = {_ROLE_TOKEN_MAP[t] for t in role_tokens}
    # Hostile-name detection: contradictory role tokens (FACT + DIM in same name)
    if len(distinct_roles) >= 2:
        return "conflict"
    # Layer 2: suffix (longest-first to avoid _F matching _FACT)
    for suffix in sorted(TABLE_ROLE_SUFFIXES.keys(), key=len, reverse=True):
        if upper.endswith(suffix):
            return TABLE_ROLE_SUFFIXES[suffix]
    # Layer 3: prefix tokens (e.g. FACT_X, DIM_X, BRIDGE_X)
    for prefix, role in _ROLE_PREFIXES:
        if upper.startswith(prefix):
            return role
    # Layer 4: infix tokens — single role token in name
    if len(distinct_roles) == 1:
        return next(iter(distinct_roles))
    return "unknown"


# Prefix patterns — name STARTS with role word followed by _
_ROLE_PREFIXES: list[tuple[str, str]] = [
    ("FACT_", "fact"),
    ("DIM_", "dim"),
    ("HIERARCHY_", "hierarchy"),
    ("BRIDGE_", "bridge"),
    ("XREF_", "xref"),
    ("LOOKUP_", "lookup"),
    ("STG_", "staging"),
    ("STAGE_", "staging"),
    ("ARCHIVE_", "archive"),
]

# Token map — any segment of the underscored name matching these = role
_ROLE_TOKEN_MAP: dict[str, str] = {
    "FACT": "fact",
    "FACTS": "fact",
    "DIM": "dim",
    "DIMS": "dim",
    "DICT": "dim",                       # dictionary table = dimension
    "HIERARCHY": "hierarchy",
    "HIER": "hierarchy",
    "DH": "hierarchy",                  # Oracle FDI convention: DW_*_DH = hierarchy
    "PRCT": "hierarchy",                # EPBCS practice hierarchy convention
    "BRIDGE": "bridge",
    "XREF": "xref",
    "LOOKUP": "lookup",
    "ARCHIVE": "archive",
    "STG": "staging",                   # HCDS_STG_*, etc.
    "STAGE": "staging",
}


def detect_scd2_from_columns(column_names: list[str]) -> tuple[bool, str]:
    """Detect SCD2 / temporal-validity from column-name evidence.

    Returns (is_scd2, evidence) where evidence is the matched pattern.
    Suffix-based detection misses tables that use Oracle's PERIOD FOR
    feature or alternative column-naming conventions:

      Classic SCD2:
        EFFECTIVE_FROM_DATE / EFFECTIVE_TO_DATE
        EFFECTIVE_START_DATE / EFFECTIVE_END_DATE
        VALID_FROM_DT / VALID_TO_DT
        START_DT / END_DT
        ROW_EFF_FROM / ROW_EFF_TO
        VERSION_NUM + EFFECTIVE_*

      Oracle Temporal Validity (12c+):
        SYS_<period>_FROM, SYS_<period>_TO
        Or any pair of TIMESTAMP columns marked with PERIOD FOR
        (PERIOD FOR is metadata-level — the columns themselves are normal,
         the periodic clause is what creates the temporal binding)

    Because PERIOD FOR is metadata, true detection requires querying
    USER_TAB_COLS for SYS-generated period boundary columns. The naive
    column-name check below catches ~80% of real-world cases but misses
    PERIOD FOR tables that use plain column names without effectivity hints.
    Full coverage requires extending the Oracle SQLcl connector to query
    DBA_TABLE_PERIODS — left as a documented gap.
    """
    if not column_names:
        return (False, "")
    upper_cols = {c.upper() for c in column_names}

    # Pattern 1: classic effective-from/to pairs
    pairs = [
        ("EFFECTIVE_FROM_DATE", "EFFECTIVE_TO_DATE"),
        ("EFFECTIVE_START_DATE", "EFFECTIVE_END_DATE"),
        ("EFF_FROM", "EFF_TO"),
        ("EFF_START_DATE", "EFF_END_DATE"),
        ("EFFECTIVE_FROM", "EFFECTIVE_TO"),
        ("VALID_FROM_DT", "VALID_TO_DT"),
        ("VALID_FROM", "VALID_TO"),
        ("START_DT", "END_DT"),
        ("ROW_EFF_FROM", "ROW_EFF_TO"),
        ("ROW_START_DT", "ROW_END_DT"),
    ]
    for start, end in pairs:
        if start in upper_cols and end in upper_cols:
            return (True, f"effective-pair: {start}/{end}")

    # Pattern 2: Oracle Temporal Validity SYS_<period>_FROM / _TO
    sys_period = any(c.startswith("SYS_") and c.endswith("_FROM") for c in upper_cols)
    sys_period_to = any(c.startswith("SYS_") and c.endswith("_TO") for c in upper_cols)
    if sys_period and sys_period_to:
        return (True, "Oracle PERIOD FOR (SYS_<period>_FROM/_TO)")

    # Pattern 3: VERSION_NUM + any effective column = SCD2 signature
    if "VERSION_NUM" in upper_cols or "VERSION_NUMBER" in upper_cols:
        if any("EFFECTIVE" in c or "VALID" in c for c in upper_cols):
            return (True, "version-num + effective column")

    return (False, "")


def looks_like_lifecycle_artifact(name: str) -> bool:
    """True for archive/backup/temp/deprecated tables that should NEVER ship in a template."""
    role = detect_table_role(name)
    return role in ("archive", "backup", "deprecated", "temp")


# ─── Versioned / dated identifiers ─────────────────────────────────
# Some shops version tables: TABLE_V1, TABLE_V2; or date-suffix: TABLE_20240101.
# These signal active versioning lifecycle which the templater needs to
# acknowledge (typically the LATEST version is the one templated; earlier
# versions are deprecated).

VERSIONED_SUFFIX_RE = re.compile(r"_V\d+$", re.IGNORECASE)
# Date suffix patterns — anchored at end of name. Each line is a distinct convention:
#   _YYYYMMDD (e.g. _20240101) — common snapshot pattern
#   _YYYYMM   (e.g. _202401)   — common monthly snapshot
#   _YYYY_MM  (e.g. _2024_03)  — alternate monthly with underscore
#   _MM_YYYY  (e.g. _03_2024)  — reversed (US-style)
#   _YYYY     (e.g. _2024)     — yearly only
DATED_SUFFIX_RES = [
    re.compile(r"_(?:20\d{2}|19\d{2})(?:[01]\d)(?:[0-3]\d)$"),   # YYYYMMDD
    re.compile(r"_(?:20\d{2}|19\d{2})(?:[01]\d)$"),               # YYYYMM
    re.compile(r"_(?:20\d{2}|19\d{2})_(?:[01]\d)$"),              # YYYY_MM
    re.compile(r"_(?:[01]\d)_(?:20\d{2}|19\d{2})$"),              # MM_YYYY
    re.compile(r"_(?:20\d{2}|19\d{2})$"),                         # YYYY
]
QUARTER_SUFFIX_RE = re.compile(r"_(?:20\d{2})_Q[1-4]$", re.IGNORECASE)


def detect_versioning(name: str) -> tuple[str, str | None]:
    """Detect whether a table name is versioned/dated.

    Returns (kind, value) where kind is 'versioned' | 'dated' | 'quartered' | 'none'.
    Check versioned first, then quartered, then each dated convention.
    """
    if m := VERSIONED_SUFFIX_RE.search(name):
        return ("versioned", m.group(0).lstrip("_"))
    if m := QUARTER_SUFFIX_RE.search(name):
        return ("quartered", m.group(0).lstrip("_"))
    for rx in DATED_SUFFIX_RES:
        if m := rx.search(name):
            return ("dated", m.group(0).lstrip("_"))
    return ("none", None)


# ─── Identifier-style detection ─────────────────────────────────────
# Different shops use different identifier conventions:
#   - SCREAMING_SNAKE_CASE (Oracle default — what most FDI customers use)
#   - Hungarian (tblCustomer, vwSales, dimProduct) — SQL Server-origin shops
#   - PascalCase (Customer, SalesOrder) — Microsoft-aligned shops
#   - mixed                 — usually a sign of multiple migrations

HUNGARIAN_PREFIXES = ("tbl", "vw", "dim", "fact", "stg", "tmp")


def detect_identifier_style(name: str) -> str:
    """Classify identifier style — useful telemetry for the classifier."""
    # Hungarian: starts with a lowercase known prefix, has CamelCase after
    for h in HUNGARIAN_PREFIXES:
        if name.startswith(h) and len(name) > len(h) and name[len(h)].isupper():
            return "hungarian"
    if name.isupper():
        return "screaming_snake"
    if name.islower():
        return "snake"
    # Has both upper and lower — likely PascalCase or mixed
    if "_" not in name and name[:1].isupper():
        return "pascal"
    return "mixed"
