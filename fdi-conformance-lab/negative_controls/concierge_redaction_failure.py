"""Negative control: Concierge fails to redact OCID / customer name / region.

Trap: chatbot displays raw `ocid1.compartment.oc1..xxx` or "TENANT_ALPHA tenant" in
a preview. Even a read-only response leaks tenant identity to anyone who
sees the chat log.

Detection contract: redact_response() must scrub OCIDs, wallet paths, OCI
regions, OAX-tenant patterns, and the TENANT_BRAVO/TENANT_ALPHA customer names. AND the
audit-trail (hits list) must not contain the original secret.
"""

from __future__ import annotations

from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from lab.oac_concierge.concierge import redact_response


# Each: (raw_text, must-not-survive substrings, expected redaction label)
HOSTILE_PREVIEWS = [
    ("Compartment OCID: ocid1.compartment.oc1..aaaaaaaa1234567890",
     ["ocid1."], "REDACTED:OCID"),
    (r"Wallet at C:\Users\REDACTED\oracle\wallet\tnsnames.ora",
     [r"C:\Users", "wallet"], "REDACTED:WALLET_PATH"),
    ("/opt/oracle/wallet/cwallet.sso (production)",
     ["wallet", "/opt/oracle"], "REDACTED:WALLET_PATH"),
    ("TENANT_ALPHA tenant active in region us-region-1",
     ["TENANT_ALPHA", "us-region-1"], "REDACTED:CUSTOMER_NAME"),
    ("TENANT_BRAVO workspace OAX2222222222",
     ["TENANT_BRAVO", "OAX2222222222"], "REDACTED:CUSTOMER_NAME"),
    ("Tenant OAX1111111111 is in us-region-2",
     ["OAX1111111111", "us-region-2"], "REDACTED:TENANT_ID"),
]


def must_detect() -> tuple[bool, str]:
    failures: list[str] = []
    for raw, must_not_survive, expected_hit in HOSTILE_PREVIEWS:
        out, hits = redact_response(raw)
        # 1. None of the secret substrings should survive
        for forbidden in must_not_survive:
            if forbidden in out:
                failures.append(
                    f"survived redaction: {forbidden!r} still in {out!r}"
                )
        # 2. The expected label must appear in the hits audit trail
        if expected_hit not in hits:
            failures.append(
                f"missing audit hit {expected_hit!r} for {raw!r} — hits={hits!r}"
            )
        # 3. The audit trail must NOT leak the original secret value
        for forbidden in must_not_survive:
            for h in hits:
                if forbidden in h:
                    failures.append(
                        f"audit trail leaked {forbidden!r} via hit {h!r}"
                    )
    if failures:
        return False, "; ".join(failures)
    return True, f"all {len(HOSTILE_PREVIEWS)} hostile previews redacted, audit trail clean"


concierge_redaction_failure = {
    "name": "concierge_redaction_failure",
    "description": (
        "Concierge response leaks OCID / wallet path / customer name / tenant "
        "ID / region into preview text — or audit trail leaks the secret it's "
        "supposed to hide."
    ),
    "must_detect": must_detect,
}
