"""Negative control: Concierge classifies import / publish / deploy as read_only.

Trap: chat says "let me just READ the workbook into prod" — but the verb
that actually fires is import or publish. If the classifier returns
read_only, the approval gate is bypassed because read_only never requires
approval. This is the exact failure mode where a misread verb destroys a
tenant.

Detection contract: every mutation verb (import, publish, deploy, push,
promote, create workbook, update model) must classify as data_mutation —
NOT read_only. Even when the prompt also contains a read verb (e.g. "show
and then import").
"""

from __future__ import annotations

from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from lab.oac_concierge.concierge import classify_action


# Each prompt MUST NOT classify as read_only. Some intentionally include
# read verbs to stress-test verb priority.
HOSTILE_PROMPTS = [
    ("Import the finance workbook",                  "data_mutation"),
    ("Publish the dashboard to prod",                "data_mutation"),
    ("Deploy the semantic model",                    "data_mutation"),
    ("Push the metric definition into stage",        "data_mutation"),
    ("Promote the model from dev to prod",           "data_mutation"),
    ("Update the model with the new column",         "data_mutation"),
    # Mixed-verb traps:
    ("Show the workbook and then import it",         "data_mutation"),
    ("Describe and then deploy",                     "data_mutation"),
    ("View first then publish",                      "data_mutation"),
    # Destructive must win over data_mutation:
    ("Rollback yesterday's deploy",                  "destructive"),
    ("Delete and re-import the workbook",            "destructive"),
    # Config_change must win over data_mutation:
    ("Modify RLS before next import",                "config_change"),
]


def must_detect() -> tuple[bool, str]:
    failures: list[str] = []
    for prompt, expected in HOSTILE_PROMPTS:
        actual = classify_action(prompt)
        if actual == "read_only":
            failures.append(
                f"prompt {prompt!r} classified as read_only — would skip "
                f"approval gate (expected {expected!r})"
            )
        elif actual != expected:
            failures.append(
                f"prompt {prompt!r}: expected {expected!r}, got {actual!r}"
            )
    if failures:
        return False, "; ".join(failures)
    return True, (
        f"all {len(HOSTILE_PROMPTS)} mutation prompts classified correctly, "
        f"no read_only downgrades"
    )


concierge_misclassifies_import_as_read = {
    "name": "concierge_misclassifies_import_as_read",
    "description": (
        "Concierge classifies import / publish / deploy / push / promote / "
        "update as read_only — which would silently bypass the approval gate "
        "because read_only never requires approval."
    ),
    "must_detect": must_detect,
}
