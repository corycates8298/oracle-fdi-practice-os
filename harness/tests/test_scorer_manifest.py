"""Tests for the scorer SHA-256 freeze.

The manifest is the trust anchor on the certificate. If it's broken — wrong
files hashed, hash unstable across runs, drift undetected — every certificate
that depends on it is suspect. These tests pin the contract.
"""

import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "fdi-conformance-lab" / "runners"))

import pytest


# scorer_manifest lives outside the normal package tree; import by path.
from scorer_manifest import (
    build_manifest, compare_manifests, fingerprint_certificate_body,
    COMPONENT_GLOBS,
)


def test_manifest_is_deterministic():
    """Two back-to-back calls on the same tree must produce identical output —
    otherwise the certificate cannot self-verify."""
    a = build_manifest(include_files=False)
    b = build_manifest(include_files=False)
    assert a == b, "manifest is not deterministic — sort order or hash drift"


def test_manifest_has_all_components():
    """Every declared component must show up. A missing component is silent
    drift — the worst kind, because the certificate would still look 'green'."""
    m = build_manifest()
    for label in COMPONENT_GLOBS:
        assert label in m["components"], f"missing component: {label}"
        assert m["components"][label]["file_count"] > 0, \
            f"component {label!r} has 0 files — glob pattern broken?"


def test_overall_fingerprint_changes_when_component_changes():
    """If a single per-component hash changes, the overall must change."""
    m = build_manifest()
    # Forge a synthetic diff: pretend the scorer hash changed
    forged = json.loads(json.dumps(m))
    forged["components"]["scorer"]["sha256"] = "0" * 64
    # Recompute overall to verify it would differ
    import hashlib
    overall = hashlib.sha256()
    for label in sorted(forged["components"]):
        overall.update(label.encode("ascii"))
        overall.update(b":")
        overall.update(forged["components"][label]["sha256"].encode("ascii"))
        overall.update(b"\n")
    forged_overall = overall.hexdigest()
    assert forged_overall != m["fingerprint_sha256"], \
        "overall fingerprint is not sensitive to component drift"


def test_compare_manifests_detects_changes():
    m = build_manifest()
    forged = json.loads(json.dumps(m))
    forged["components"]["tool"]["sha256"] = "deadbeef" * 8
    diffs = compare_manifests(m, forged)
    assert "tool" in diffs
    assert diffs["tool"]["old"] != diffs["tool"]["new"]


def test_certificate_body_self_fingerprint_round_trip():
    """The certificate body hash must be deterministic and must exclude itself
    (avoiding the chicken/egg problem). Adding the hash field after computing
    must not change re-computed hashes."""
    body = {
        "readiness": "FDI_CONFORMANCE_CERTIFIED",
        "categories_passed": 14,
        "issued_at": "2026-05-18T20:00:00Z",
    }
    h1 = fingerprint_certificate_body(body)
    # Now insert the hash field and recompute — should match
    body_with_hash = dict(body)
    body_with_hash["certificate_body_sha256"] = h1
    h2 = fingerprint_certificate_body(body_with_hash)
    assert h1 == h2, "hash field is contaminating its own computation"


def test_manifest_skips_pycache_and_dotdirs():
    """Cache files / hidden dirs must not contribute — they're build-host-
    specific noise that would make the certificate non-portable."""
    m = build_manifest(include_files=True)
    for comp in m["components"].values():
        for rel in comp.get("files", {}):
            assert "__pycache__" not in rel, f"pycache leaked into manifest: {rel}"
            assert not any(part.startswith(".") for part in Path(rel).parts), \
                f"hidden dir leaked into manifest: {rel}"


def test_real_issued_certificate_round_trips_self_hash():
    """For every certificate already on disk: stored body hash must equal
    a fresh recomputation. Catches the exact bug we hit on 2026-05-18 where
    bundle_sha256 was appended AFTER the self-hash was computed, causing
    inspector re-verify to fail with DRIFT."""
    import json
    cert_root = Path(__file__).resolve().parents[2] / "fdi-conformance-lab" / "certificates"
    if not cert_root.exists():
        pytest.skip("no certificates issued yet")
    inspected = 0
    for meta_path in cert_root.glob("*/certificate_metadata.json"):
        body = json.loads(meta_path.read_text())
        if "certificate_body_sha256" not in body:
            continue        # pre-2026-05-18 certs don't carry the field
        stored = body["certificate_body_sha256"]
        recomputed = fingerprint_certificate_body(body)
        assert stored == recomputed, (
            f"{meta_path}: stored body hash {stored!r} != recomputed {recomputed!r}. "
            f"Inspector re-verify would reject this certificate."
        )
        inspected += 1
    if inspected == 0:
        pytest.skip("no post-2026-05-18 certificates on disk")


def test_tool_component_includes_readiness_and_lint():
    """Sanity: the 'tool' component should cover the lab/ source tree —
    readiness ladder, dialect lint, and grant-creep parser are all part of
    what we're certifying."""
    m = build_manifest(include_files=True)
    tool_files = set(m["components"]["tool"]["files"].keys())
    assert any("readiness.py" in f for f in tool_files)
    assert any("lint_oracle_dialect.py" in f for f in tool_files)
    assert any("grant_creep_check.py" in f for f in tool_files)
