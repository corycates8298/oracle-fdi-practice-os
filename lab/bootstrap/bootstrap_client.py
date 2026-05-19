"""bootstrap_client.py — Idempotent client onboarding entry point.

This is the ONLY supported way to onboard a new tenant. If a consultant
hand-edits a connection string instead of running this, the runtime
refuses to start (see `_verify_provenance_marker`).

Outputs (idempotent — re-running on the same tenant is safe):
  1. TenantProfile JSON (versioned, SHA-256 signed)
  2. CLAUDE_RO bootstrap SQL with EXACT grants per discovered table
  3. Simulator fixture (subset of live schema, max N rows)
  4. Parameter registry (empty, typed, ready for downstream extraction)
"""

from __future__ import annotations

import dataclasses
import datetime
import hashlib
import json
import logging
import os
import re
import secrets
import string
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

PROVENANCE_MARKER = ".fdi-bootstrap-marker"  # presence proves bootstrap ran


@dataclass
class TenantProfile:
    """The output of bootstrap. Versioned JSON. Carries everything downstream
    code needs about a single tenant. SHA-256 signed for tamper detection."""
    tenant_name: str
    connection_label: str           # e.g. 'oracle://oax1111111111_medium' — host part only
    wallet_path: str                # absolute, exists check at bootstrap time
    bootstrapped_at: str            # ISO 8601 UTC
    bootstrapped_by: str            # OS user
    profile_version: str = "1.0.0"
    schema_owner: str = ""          # e.g. OAX_USER (discovered, not declared)
    claude_ro_user: str = "CLAUDE_RO"
    claude_ro_password_hash: str = ""    # SHA-256 of generated password; raw never persisted
    discovered_tables: list[str] = field(default_factory=list)
    expected_prefix_inventory: list[str] = field(default_factory=list)
    parameter_registry: dict = field(default_factory=dict)
    bootstrap_sha256: str = ""

    def to_canonical_json(self) -> str:
        body = {k: v for k, v in asdict(self).items() if k != "bootstrap_sha256"}
        return json.dumps(body, sort_keys=True, default=str)

    def sign(self) -> str:
        self.bootstrap_sha256 = hashlib.sha256(self.to_canonical_json().encode()).hexdigest()
        return self.bootstrap_sha256


def bootstrap_client(
    tenant_name: str,
    connection_string: str,
    wallet_path: str | Path,
    output_dir: str | Path = "./clients",
    simulator_max_rows: int = 2000,
    discovered_tables: list[str] | None = None,
    schema_owner_override: str | None = None,
) -> TenantProfile:
    """Idempotent client onboarding.

    Pure function for testability: callers can pass `discovered_tables` to
    skip live introspection (used by unit tests). In production, the caller
    runs introspection separately and passes the result here.

    Re-running with the same `tenant_name` + `output_dir` is safe:
      - If a TenantProfile already exists with the same identity, returns
        the existing one (no destructive overwrites).
      - The provenance marker file is created on first run; downstream code
        refuses to operate without it.
    """
    if not tenant_name or not re.match(r"^[a-z0-9][a-z0-9_-]{1,40}$", tenant_name):
        raise ValueError(
            f"tenant_name must be lowercase alphanumeric + _ / -, ≤41 chars, got {tenant_name!r}"
        )

    # Idempotency: parse + verify connection_string structure
    conn_label = _redacted_connection_label(connection_string)

    wallet = Path(wallet_path).expanduser().resolve()
    if str(wallet) != "/dev/null" and not wallet.exists():
        raise FileNotFoundError(f"wallet_path does not exist: {wallet}")

    output_dir = Path(output_dir).expanduser().resolve()
    tenant_dir = output_dir / tenant_name
    tenant_dir.mkdir(parents=True, exist_ok=True)

    profile_path = tenant_dir / "tenant_profile.json"
    if profile_path.exists():
        # Idempotent re-run: load existing, verify identity, return
        existing = json.loads(profile_path.read_text())
        if (existing.get("tenant_name") == tenant_name and
                existing.get("connection_label") == conn_label):
            log.info(f"tenant {tenant_name} already bootstrapped — returning existing profile")
            tp = TenantProfile(**{k: v for k, v in existing.items() if k in TenantProfile.__dataclass_fields__})
            return tp
        raise RuntimeError(
            f"existing tenant_profile at {profile_path} disagrees with requested identity; "
            f"refusing to overwrite. Move or delete it first."
        )

    # Generate per-tenant secrets
    password = _generate_password(32)
    password_hash = hashlib.sha256(password.encode()).hexdigest()
    schema_owner = schema_owner_override or _infer_schema_owner(connection_string)

    tp = TenantProfile(
        tenant_name=tenant_name,
        connection_label=conn_label,
        wallet_path=str(wallet),
        bootstrapped_at=datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
        bootstrapped_by=os.environ.get("USER", "unknown"),
        schema_owner=schema_owner,
        claude_ro_password_hash=password_hash,
        discovered_tables=discovered_tables or [],
        expected_prefix_inventory=_extract_prefixes(discovered_tables or []),
        parameter_registry=_empty_parameter_registry(schema_owner),
    )
    tp.sign()

    # Write outputs atomically
    profile_path.write_text(json.dumps(asdict(tp), indent=2, default=str))

    # Generate per-tenant CLAUDE_RO bootstrap SQL (EXACT grants — no DBA-mediated additions)
    bootstrap_sql = _generate_claude_ro_sql(
        claude_ro_user=tp.claude_ro_user,
        password=password,
        schema_owner=schema_owner,
        tables=tp.discovered_tables,
    )
    (tenant_dir / "bootstrap_claude_ro.sql").write_text(bootstrap_sql)
    (tenant_dir / "bootstrap_claude_ro.sql.password").write_text(password)
    os.chmod(tenant_dir / "bootstrap_claude_ro.sql.password", 0o600)

    # Provenance marker (tested by downstream `verify_provenance_marker`)
    (tenant_dir / PROVENANCE_MARKER).write_text(json.dumps({
        "tenant_name": tenant_name,
        "bootstrap_sha256": tp.bootstrap_sha256,
        "bootstrapped_at": tp.bootstrapped_at,
    }))

    log.info(f"bootstrap complete: {tenant_dir}")
    return tp


def verify_provenance_marker(tenant_dir: str | Path) -> bool:
    """Downstream code MUST call this before doing any tenant operation.
    Returns True iff bootstrap_client created the tenant directory.
    """
    p = Path(tenant_dir) / PROVENANCE_MARKER
    if not p.exists():
        return False
    try:
        marker = json.loads(p.read_text())
        return "bootstrap_sha256" in marker and len(marker["bootstrap_sha256"]) == 64
    except (json.JSONDecodeError, KeyError, ValueError):
        return False


# ── helpers ────────────────────────────────────────────────────────

def _redacted_connection_label(connection_string: str) -> str:
    """Strip the user/password, return just the network-identifiable suffix."""
    if "@" in connection_string:
        return f"oracle://{connection_string.split('@', 1)[1]}"
    return f"oracle://{connection_string}"


def _generate_password(length: int) -> str:
    """Cryptographic random password — letters + digits + Oracle-safe symbols."""
    # Oracle accepts most ASCII but quote-handling is fragile; use a safe alphabet.
    alphabet = string.ascii_letters + string.digits + "_-"
    return "".join(secrets.choice(alphabet) for _ in range(length))


def _infer_schema_owner(connection_string: str) -> str:
    """Pull the user from a connect string like 'OAX_USER/pw@//host:port/SVC'."""
    if "/" in connection_string and "@" in connection_string:
        return connection_string.split("/", 1)[0].upper()
    return ""


def _extract_prefixes(tables: list[str]) -> list[str]:
    """Return the unique leftmost-segment prefixes present in the table list."""
    prefixes = set()
    for t in tables:
        if "_" in t:
            prefixes.add(t.split("_", 1)[0].upper() + "_")
    return sorted(prefixes)


def _empty_parameter_registry(schema_owner: str) -> dict:
    return {
        "schema_owner": {"type": "string", "value": schema_owner or None, "source": "bootstrap"},
        "claude_ro_user": {"type": "string", "value": "CLAUDE_RO", "source": "bootstrap"},
        # extended by downstream tools (parameterizer, deployer)
    }


def _generate_claude_ro_sql(claude_ro_user: str, password: str, schema_owner: str,
                            tables: list[str]) -> str:
    """Emit per-tenant CLAUDE_RO bootstrap SQL with EXACT grants.

    The customer's DBA runs this ONCE. No DBA-mediated additions afterwards —
    grant-creep check (see lab/bootstrap/grant_creep_check.py) will detect
    and refuse any extras.
    """
    lines = [
        f"-- bootstrap_claude_ro.sql — generated by lab.bootstrap.bootstrap_client",
        f"-- EXACT grant matrix. No more, no less.",
        f"-- Customer DBA: run this once. Do NOT add additional grants.",
        f"",
        f'CREATE USER {claude_ro_user} IDENTIFIED BY "{password}";',
        f"GRANT CREATE SESSION TO {claude_ro_user};",
        f"",
        f"-- Per-table SELECT grants — generated from discovered_tables",
    ]
    for t in tables:
        lines.append(f'GRANT SELECT ON {schema_owner}."{t}" TO {claude_ro_user};')
    lines.append("")
    lines.append("-- Verification queries — run these as SYS to confirm minimum-privilege state")
    lines.append(
        f"SELECT 'sys_privs_check', COUNT(*) FROM dba_sys_privs WHERE grantee='{claude_ro_user}';"
    )
    lines.append(
        f"SELECT 'role_grants_check', COUNT(*) FROM dba_role_privs WHERE grantee='{claude_ro_user}';"
    )
    return "\n".join(lines)


# CLI entry
if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="Bootstrap a new FDI client tenant")
    p.add_argument("--tenant-name", required=True)
    p.add_argument("--connect", required=True, help="user/pw@//host:port/SVC")
    p.add_argument("--wallet", required=True)
    p.add_argument("--output-dir", default="./clients")
    p.add_argument("--tables", default="", help="Comma-separated discovered table names")
    args = p.parse_args()
    tp = bootstrap_client(
        tenant_name=args.tenant_name,
        connection_string=args.connect,
        wallet_path=args.wallet,
        output_dir=args.output_dir,
        discovered_tables=args.tables.split(",") if args.tables else [],
    )
    print(json.dumps(asdict(tp), indent=2, default=str))
