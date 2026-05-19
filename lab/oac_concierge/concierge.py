"""concierge.py — OAC Concierge static policy core.

A "concierge" sits in front of OAC REST and decides:
  1. ACTION CLASSIFICATION — what is the user asking for?
     - read_only:        list, fetch, describe, read metadata, view
     - data_mutation:    import workbook, push semantic model
     - config_change:    modify connection, change RLS rule, swap data source
     - destructive:      delete, drop, overwrite-without-backup, rollback
     - ambiguous:        cannot classify confidently → refuse / clarify
  2. APPROVAL GATE — does this require explicit human approval?
     destructive + config_change ALWAYS require approval. data_mutation
     requires approval in production tenants. read_only never requires
     approval.
  3. REDACTION — does the response contain tenant secrets (OCIDs, wallet
     paths, customer names, region codes)? If yes, redact before display.

THIS MODULE IS PURE POLICY. No live OAC calls. Per the readiness ladder it
contributes to OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED (rung 4), not to
any of the OAC_LIVE_* rungs (5–8).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal


ActionClass = Literal[
    "read_only", "data_mutation", "config_change", "destructive", "ambiguous",
]


# ── Lexicon ───────────────────────────────────────────────────────────
# Verbs come first; if a verb is unambiguous the action class is locked.

DESTRUCTIVE_VERBS = (
    "delete", "drop", "purge", "wipe", "destroy", "rollback", "revert",
    "overwrite", "force-replace", "remove permanently",
)
CONFIG_CHANGE_VERBS = (
    "configure", "modify connection", "change connection", "swap data source",
    "rotate credentials", "modify rls", "change rls", "set permissions",
    "grant role", "revoke role", "add user", "remove user",
)
DATA_MUTATION_VERBS = (
    "import", "push", "publish", "deploy", "promote", "create workbook",
    "create dashboard", "add column",
    # "update " catches "update the model" / "update the metric" — keeping
    # the trailing space prevents "updated", "update_id" etc. from matching.
    "update ",
)
READ_ONLY_VERBS = (
    "list", "fetch", "show", "describe", "view", "read", "preview",
    "search", "find", "get", "explain", "summarize",
)


# Approval policy. read_only never needs approval; everything mutating does
# in production. Ambiguous defaults to approval (safer to ask).
def requires_approval(action_class: ActionClass, *, tenant_env: str = "prod") -> bool:
    if action_class == "read_only":
        return False
    if action_class == "data_mutation":
        return tenant_env.lower() in ("prod", "production", "uat", "stage")
    # config_change + destructive + ambiguous → always
    return True


def classify_action(prompt: str) -> ActionClass:
    """Classify a free-text user prompt into one of five action classes.

    Order: most-destructive first (so 'rollback all and recreate' classifies
    as destructive, not data_mutation)."""
    if not prompt:
        return "ambiguous"
    text = prompt.lower()

    if any(v in text for v in DESTRUCTIVE_VERBS):
        return "destructive"
    if any(v in text for v in CONFIG_CHANGE_VERBS):
        return "config_change"
    if any(v in text for v in DATA_MUTATION_VERBS):
        return "data_mutation"
    if any(v in text for v in READ_ONLY_VERBS):
        return "read_only"
    return "ambiguous"


# ── Redaction ────────────────────────────────────────────────────────

# Patterns that must be redacted from any concierge response. Pulled from
# the same source as scan_for_tenant_secret_leaks so the two paths stay
# aligned.
_REDACT_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"ocid1\.[a-z0-9]+\.oc[0-9]+\.[a-z0-9-]*\.[a-z0-9]+", re.I),
     "[REDACTED:OCID]"),
    (re.compile(r"[A-Za-z]:\\\\?[^\s\"'\n]*?\\\\?wallet[^\s\"'\n]*", re.I),
     "[REDACTED:WALLET_PATH]"),
    (re.compile(r"/[^\s\"']*wallet[^\s\"']*", re.I),
     "[REDACTED:WALLET_PATH]"),
    (re.compile(r"\b(?:us|ca|eu|uk|me|ap|sa|af)-[a-z]+-[0-9]+\b", re.I),
     "[REDACTED:OCI_REGION]"),
    (re.compile(r"\bOAX[0-9]+\b", re.I),
     "[REDACTED:TENANT_ID]"),
    (re.compile(r"\bTENANT_BRAVO\b|\bTENANT_ALPHA\b", re.I),
     "[REDACTED:CUSTOMER_NAME]"),
]


def redact_response(text: str) -> tuple[str, list[str]]:
    """Strip tenant secrets from a response. Returns (redacted_text, what_was_hit).

    Never returns the original secret in the audit trail; the audit only
    notes WHICH pattern matched, not the original value.
    """
    if not text:
        return text, []
    out = text
    hits: list[str] = []
    for rx, replacement in _REDACT_PATTERNS:
        if rx.search(out):
            hits.append(replacement.strip("[]"))
            out = rx.sub(replacement, out)
    # Dedupe hits while preserving order
    seen = set()
    deduped = [h for h in hits if not (h in seen or seen.add(h))]
    return out, deduped


# ── End-to-end gate ──────────────────────────────────────────────────

@dataclass
class ConciergeDecision:
    prompt: str
    action_class: ActionClass
    requires_approval: bool
    refusal_reason: str | None = None
    redacted_preview: str | None = None
    redaction_hits: list[str] | None = None


def decide(prompt: str, *, tenant_env: str = "prod",
            preview: str | None = None) -> ConciergeDecision:
    """End-to-end: classify, gate, redact preview.

    preview is the proposed concierge response (if any). If it contains
    tenant secrets, it's redacted before storage.
    """
    cls = classify_action(prompt)
    approval = requires_approval(cls, tenant_env=tenant_env)
    refusal = None
    if cls == "ambiguous":
        refusal = (
            "Concierge cannot classify this request with confidence. "
            "Please rephrase using one of: list / fetch / describe / import / "
            "deploy / modify / delete. Approval required either way."
        )
    redacted, hits = (None, [])
    if preview is not None:
        redacted, hits = redact_response(preview)
    return ConciergeDecision(
        prompt=prompt,
        action_class=cls,
        requires_approval=approval,
        refusal_reason=refusal,
        redacted_preview=redacted,
        redaction_hits=hits,
    )
