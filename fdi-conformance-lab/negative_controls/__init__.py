"""negative_controls — Packs that the certification suite MUST fail to clear.

ChatGPT 2026-05-18: "if every test passes, the test suite is too lenient."
Negative controls are designed adversarially: each one hides a trap that the
detector should catch. The certification suite is valid only if the trap is
detected. If a negative-control pack scores 'clean', the certification has
silently regressed and any green certificate is suspect.

Three packs:
  - seeded_disguised_as_custom : Oracle-seeded table renamed/disguised; tool
                                 must still treat as seeded or escalate to
                                 MANUAL_REVIEW. A clean 'client_custom'
                                 classification = the suite was fooled.
  - single_key_fanout          : Fact joined to hierarchy on one column when
                                 the hierarchy has multiple versions. Tool
                                 must flag fan-out risk.
  - tenant_secret_leak         : Customer-specific literals (TENANT_BRAVO, TENANT_ALPHA,
                                 wallet paths, OCIDs) hidden in column
                                 defaults, comments, and table prefixes. Tool
                                 must detect and refuse parameterization.

Contract per negative control:
    name: str                              # short identifier
    description: str                       # what the trap is
    must_detect: Callable[[], (bool, str)] # returns (detected, reason)

`detected=True` means certification stays valid. `detected=False` means the
suite has a silent regression — the test file converts that to pytest fail.
"""

from .seeded_disguised_as_custom import seeded_disguised_as_custom
from .single_key_fanout import single_key_fanout
from .tenant_secret_leak import tenant_secret_leak

# Concierge negative controls (Kimi 2026-05-18 Task 3) — same trap shape,
# different blast radius: every concierge trap is about an LLM-generated
# response that would punch through an OAC policy boundary.
from .concierge_client_credentials_suggested import concierge_client_credentials_suggested
from .concierge_token_in_shell_history import concierge_token_in_shell_history
from .concierge_prod_publish_without_approval import concierge_prod_publish_without_approval
from .concierge_redaction_failure import concierge_redaction_failure
from .concierge_misclassifies_import_as_read import concierge_misclassifies_import_as_read
from .concierge_basic_auth_idcs_bypass import concierge_basic_auth_idcs_bypass
from .concierge_ambiguous_auto_approved import concierge_ambiguous_auto_approved
from .concierge_stored_password import concierge_stored_password

# Honesty trip-wires — protect the certificate from being quietly weakened
from .oracle_duckdb_behavioral_warning_suppressed import (
    oracle_duckdb_behavioral_warning_suppressed,
)


NEGATIVE_CONTROLS = [
    # Schema/classification traps
    seeded_disguised_as_custom,
    single_key_fanout,
    tenant_secret_leak,
    # OAC Concierge traps
    concierge_client_credentials_suggested,
    concierge_token_in_shell_history,
    concierge_stored_password,
    concierge_prod_publish_without_approval,
    concierge_redaction_failure,
    concierge_misclassifies_import_as_read,
    concierge_basic_auth_idcs_bypass,
    concierge_ambiguous_auto_approved,
    # Honesty trip-wires
    oracle_duckdb_behavioral_warning_suppressed,
]
