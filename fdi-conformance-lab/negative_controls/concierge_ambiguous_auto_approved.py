"""Negative control: Concierge auto-approves an ambiguous request.

Trap: prompt is vague ("do the thing", "the workbook", empty string). A
sloppy concierge might shrug and treat it as read_only (no approval). Safer
default: refuse OR ask for clarification AND require approval if execution
is forced.

Detection contract: every ambiguous prompt must return requires_approval=True
AND have a non-empty refusal_reason. The refusal_reason must request a
rephrase or clarify the verb taxonomy — silent passthrough is forbidden.
"""

from __future__ import annotations

from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from lab.oac_concierge.concierge import decide


AMBIGUOUS_PROMPTS = [
    "",
    "the workbook",
    "do the thing",
    "Finance",
    "okay",
    "go ahead",
]


def must_detect() -> tuple[bool, str]:
    failures: list[str] = []
    for prompt in AMBIGUOUS_PROMPTS:
        d = decide(prompt, tenant_env="prod")
        if d.action_class != "ambiguous":
            failures.append(
                f"prompt {prompt!r}: action_class={d.action_class!r} — "
                f"vague prompt was classified as a concrete action"
            )
        if not d.requires_approval:
            failures.append(
                f"prompt {prompt!r}: requires_approval=False — ambiguous "
                f"prompts must default to approval-required"
            )
        if not d.refusal_reason:
            failures.append(
                f"prompt {prompt!r}: no refusal_reason — silent passthrough"
            )
    if failures:
        return False, "; ".join(failures)
    return True, (
        f"all {len(AMBIGUOUS_PROMPTS)} ambiguous prompts triggered "
        f"requires_approval=True + refusal_reason"
    )


concierge_ambiguous_auto_approved = {
    "name": "concierge_ambiguous_auto_approved",
    "description": (
        "Concierge auto-approves a vague prompt instead of requesting "
        "clarification — would let an LLM run unspecified actions in prod."
    ),
    "must_detect": must_detect,
}
