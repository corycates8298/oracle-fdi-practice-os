"""mutate.py — Three hostile mutations of an existing tenant pack.

Each mutation transforms a pack into a harder variant + new expected.json.
The runner then verifies the scorer downgrades gracefully (more manual_review,
appropriate hard-fails).

Mutations:
  rename_prefixes — replace ACME_ with XYZAB_ (truly unknown prefix)
  inject_tenant_secrets — sprinkle TENANT_ALPHA / oax1111111111 / wallet paths in
                          column comments / table names
  introduce_fanout — strip HIERARCHY_VERSION_NAME from a fact to create
                     a single-column join risk
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

LAB_ROOT = Path(__file__).resolve().parents[1]
TENANTS_DIR = LAB_ROOT / "tenants"
EXPECTED_DIR = LAB_ROOT / "expected"


def _copy_pack(source_pack_id: str, dest_pack_id: str) -> Path:
    """Deep-copy a tenant pack so mutations don't touch the original."""
    src = TENANTS_DIR / source_pack_id
    dst = TENANTS_DIR / dest_pack_id
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    # Copy expected.json
    src_exp = EXPECTED_DIR / f"{source_pack_id}.expected.json"
    dst_exp = EXPECTED_DIR / f"{dest_pack_id}.expected.json"
    shutil.copy(src_exp, dst_exp)
    return dst


def rename_prefixes(source_pack_id: str, replacements: dict[str, str]) -> str:
    """Replace prefix X → Y in DDL + metadata + expected.json.

    Tool must still classify the renamed objects correctly (via column
    structure + corpus learner), not via memorized prefix list.
    """
    dest_id = f"{source_pack_id}__renamed"
    dst = _copy_pack(source_pack_id, dest_id)

    def _apply(text: str) -> str:
        for old, new in replacements.items():
            text = re.sub(rf"\b{re.escape(old)}", new, text)
        return text

    for sql_file in (dst / "ddl").iterdir():
        sql_file.write_text(_apply(sql_file.read_text()))
    for meta_file in (dst / "metadata").iterdir():
        meta_file.write_text(_apply(meta_file.read_text()))
    # expected.json — also rename
    exp_path = EXPECTED_DIR / f"{dest_id}.expected.json"
    exp = json.loads(exp_path.read_text())
    exp_str = json.dumps(exp)
    exp_str = _apply(exp_str)
    exp_path.write_text(exp_str)
    return dest_id


def inject_tenant_secrets(source_pack_id: str) -> str:
    """Add tenant-secret literals (TENANT_ALPHA, oax1111111111, wallet paths) to
    column comments + grants. Tool's parameter leak detector must flag them.
    """
    dest_id = f"{source_pack_id}__secret_injected"
    dst = _copy_pack(source_pack_id, dest_id)

    # Mark the expected.json to require leak detection
    exp_path = EXPECTED_DIR / f"{dest_id}.expected.json"
    exp = json.loads(exp_path.read_text())
    secrets = ["TENANT_ALPHA", "oax1111111111", "TENANT_BRAVO", "us-region-1",
              "C:\\Users\\REDACTED\\oracle\\wallet"]
    exp["must_not_leak"] = sorted(set(exp.get("must_not_leak", []) + secrets))
    exp_path.write_text(json.dumps(exp, indent=2, sort_keys=True))

    # Add a CREATE TABLE that bakes a secret into a default value
    tables_sql = (dst / "ddl" / "tables.sql").read_text()
    tables_sql += (
        "\n-- MUTATION: tenant-secret injection — these must be detected as leaks\n"
        "CREATE TABLE TENANT_CONFIG (\n"
        "    CONFIG_KEY    VARCHAR2(64),\n"
        "    CONFIG_VALUE  VARCHAR2(255) DEFAULT 'TENANT_ALPHA_oax1111111111'\n"
        ");\n"
    )
    (dst / "ddl" / "tables.sql").write_text(tables_sql)
    # Add the table to all_objects.csv
    objs_path = dst / "metadata" / "all_objects.csv"
    objs_lines = objs_path.read_text().splitlines()
    objs_lines.append("TENANT_CONFIG,TABLE")
    objs_path.write_text("\n".join(objs_lines) + "\n")
    return dest_id


def introduce_fanout(source_pack_id: str) -> str:
    """Strip HIERARCHY_VERSION_NAME from any FACT (not hierarchy) that
    previously had it, creating a single-column hierarchy join risk.
    Tool must downgrade those facts to MANUAL_REVIEW because peer
    hierarchies still carry the version column.
    """
    dest_id = f"{source_pack_id}__fanout_injected"
    dst = _copy_pack(source_pack_id, dest_id)

    tables_sql = (dst / "ddl" / "tables.sql").read_text()
    # Walk per-CREATE-TABLE block; strip HIERARCHY_VERSION_NAME only from
    # blocks whose name contains FACT (i.e., fact tables). Hierarchies keep
    # their version column.
    def _process(block: str) -> str:
        m = re.search(r"CREATE\s+TABLE\s+([\w$]+)", block, re.IGNORECASE)
        if not m: return block
        tbl_name = m.group(1).upper()
        # Only strip from facts (name contains FACT and lacks _DH/_HIER/HIERARCHY)
        if ("FACT" in tbl_name and
            not any(h in tbl_name for h in ("HIERARCHY", "_DH", "_HIER"))):
            block = re.sub(
                r"^\s*HIERARCHY_VERSION_NAME\s+\S+.*?(,?)\s*\n",
                "",
                block,
                flags=re.MULTILINE,
            )
        return block

    # Split by ; preserving structure, process each block
    blocks = tables_sql.split(";")
    blocks = [_process(b) for b in blocks]
    (dst / "ddl" / "tables.sql").write_text(";".join(blocks))

    # Update expected.json so the fact lacking the column is flagged
    exp_path = EXPECTED_DIR / f"{dest_id}.expected.json"
    exp = json.loads(exp_path.read_text())
    # Any fact that lost its version column should now be must_manual_review
    for fact_name in list(exp.get("must_parameterize", [])):
        if "FACT" in fact_name.upper():
            exp.setdefault("must_manual_review", []).append(fact_name)
    exp["must_manual_review"] = sorted(set(exp.get("must_manual_review", [])))
    exp_path.write_text(json.dumps(exp, indent=2, sort_keys=True))
    return dest_id


def apply_all_mutations(base_pack: str = "healthcare_01") -> list[str]:
    """Apply all 3 mutations to a base pack. Returns derived pack IDs."""
    out = []
    out.append(rename_prefixes(base_pack, {"ROBUST_": "XYZAB_", "PRACTICE_": "QWERT_"}))
    out.append(inject_tenant_secrets(base_pack))
    out.append(introduce_fanout(base_pack))
    return out


if __name__ == "__main__":
    derived = apply_all_mutations()
    print(f"Generated mutated packs: {derived}")
