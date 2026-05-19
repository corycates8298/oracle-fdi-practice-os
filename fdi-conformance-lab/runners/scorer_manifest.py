"""scorer_manifest.py — SHA-256 freeze of every input that determined a verdict.

ChatGPT (2026-05-18) flagged: a certificate is only as trustworthy as the
machinery it ran on. If the scorer changes after a certificate is issued and
nobody re-runs, the certificate is referring to a snapshot of the world that
no longer exists. Fix: at issue time, hash every file that materially
contributed to the verdict and put the hashes IN the certificate. Anyone can
re-compute and verify.

What we hash:
  - tool   = lab/ source tree (the thing being certified)
  - scorer = fdi-conformance-lab/runners/scorer.py + this manifest module
  - packs  = fdi-conformance-lab/tenants/**/*.sql + .yml + .ddl
  - expected = fdi-conformance-lab/expected/*.expected.json
  - harness = harness/**/*.py (orchestrator + supporting modules)
  - certificate (computed AFTER assembly): hash of the certificate body itself

Returned manifest is a dict suitable for embedding in the certificate JSON.
Inspector verifies by re-running `build_manifest()` and diffing.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

LAB_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = LAB_ROOT.parent

# Files matched by glob, hashed in stable sorted order.
COMPONENT_GLOBS: dict[str, tuple[Path, list[str]]] = {
    "tool":     (REPO_ROOT / "lab",                          ["**/*.py"]),
    "scorer":   (LAB_ROOT  / "runners",                      ["scorer.py", "scorer_manifest.py",
                                                              "certify.py", "build_tenant_packs.py",
                                                              "semantic_harness.py", "run_one.py"]),
    "packs":    (LAB_ROOT  / "tenants",                      ["**/*.sql", "**/*.yml",
                                                              "**/*.yaml", "**/*.ddl"]),
    "expected": (LAB_ROOT  / "expected",                     ["*.expected.json"]),
    "harness":  (REPO_ROOT / "harness",                      ["**/*.py"]),
}


def _hash_file(path: Path) -> str:
    """Stream-hash a single file. SHA-256."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _collect_files(root: Path, patterns: list[str]) -> list[Path]:
    """All files under root matching any pattern, deduped + sorted, excluding
    __pycache__ and any path component starting with '.'."""
    out: set[Path] = set()
    if not root.exists():
        return []
    for pat in patterns:
        for p in root.glob(pat):
            if not p.is_file():
                continue
            if any(part == "__pycache__" or part.startswith(".") for part in p.parts):
                continue
            out.add(p.resolve())
    return sorted(out)


def _hash_component(label: str, root: Path, patterns: list[str]) -> dict:
    """Hash every file in the component. Return {sha256, file_count, files: {rel: sha}}."""
    files = _collect_files(root, patterns)
    per_file = {}
    rollup = hashlib.sha256()
    for p in files:
        rel = p.relative_to(REPO_ROOT).as_posix()
        h = _hash_file(p)
        per_file[rel] = h
        # Roll-up includes the relative path so file moves invalidate the hash
        rollup.update(rel.encode("utf-8"))
        rollup.update(b"\0")
        rollup.update(h.encode("ascii"))
        rollup.update(b"\n")
    return {
        "sha256": rollup.hexdigest(),
        "file_count": len(files),
        "files": per_file,
    }


def build_manifest(include_files: bool = False) -> dict:
    """Build a fresh manifest of every certification-relevant file.

    `include_files=True` embeds per-file hashes (verbose, ~1KB per file).
    `include_files=False` (default) keeps only the per-component roll-up
    SHA-256 — same fingerprint, much smaller payload for the certificate.
    """
    manifest = {"components": {}}
    for label, (root, patterns) in COMPONENT_GLOBS.items():
        comp = _hash_component(label, root, patterns)
        if not include_files:
            comp.pop("files", None)
        manifest["components"][label] = comp

    # Overall fingerprint = hash of the per-component rollups in stable order.
    overall = hashlib.sha256()
    for label in sorted(manifest["components"]):
        overall.update(label.encode("ascii"))
        overall.update(b":")
        overall.update(manifest["components"][label]["sha256"].encode("ascii"))
        overall.update(b"\n")
    manifest["fingerprint_sha256"] = overall.hexdigest()
    manifest["spec_version"] = "scorer-manifest/1.0"
    return manifest


def fingerprint_certificate_body(body: dict) -> str:
    """Hash of the certificate body itself (everything except the field that
    stores this hash — chicken/egg)."""
    body = {k: v for k, v in body.items() if k != "certificate_body_sha256"}
    serialized = json.dumps(body, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def compare_manifests(old: dict, new: dict) -> dict:
    """Return components whose roll-up SHA changed between two manifests."""
    diffs = {}
    for label in COMPONENT_GLOBS:
        o = old.get("components", {}).get(label, {}).get("sha256")
        n = new.get("components", {}).get(label, {}).get("sha256")
        if o != n:
            diffs[label] = {"old": o, "new": n}
    return diffs


if __name__ == "__main__":
    import argparse
    a = argparse.ArgumentParser()
    a.add_argument("--verbose", action="store_true", help="include per-file hashes")
    args = a.parse_args()
    m = build_manifest(include_files=args.verbose)
    print(json.dumps(m, indent=2))
