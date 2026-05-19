"""Templates #6 — Kahn topological sort + cycle detection.

Kimi's required test:
    def test_cycle_detection():
        manifest = {'a': {'requires': ['b']}, 'b': {'requires': ['a']}}
        with pytest.raises(CycleError):
            topological_order(manifest)
"""
import sys, tempfile, yaml
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest
from lab.manifest import (
    load_manifest, load_parameter_schema, cross_validate,
    topological_order, ManifestValidationError,
)


def _write_manifest(td: Path, artifacts: list[dict]) -> Path:
    """Helper: write a minimal manifest.yaml with the given artifacts."""
    p = td / "m.yaml"
    p.write_text(yaml.safe_dump({"template": {
        "id": "t", "name": "t", "version": "1.0.0", "authored_by": "x",
        "authored_at": "2026-05-18", "description": "test",
        "fdi_compatibility": {"min": "26.A", "max": "27.B"},
        "parameters": [],
        "artifacts": artifacts,
    }}))
    return p


def _empty_schema(td: Path) -> Path:
    p = td / "p.yaml"
    p.write_text(yaml.safe_dump({"parameters": {}}))
    return p


def test_simple_topo_sort():
    td = Path(tempfile.mkdtemp())
    p = _write_manifest(td, [
        {"kind": "physical-ddl", "file": "001.sql", "requires": []},
        {"kind": "physical-ddl", "file": "002.sql", "requires": ["001.sql"]},
        {"kind": "physical-ddl", "file": "003.sql", "requires": ["001.sql", "002.sql"]},
    ])
    order = topological_order(load_manifest(p))
    assert order == ["001.sql", "002.sql", "003.sql"]


def test_cycle_detection():
    """Kimi's exact test."""
    td = Path(tempfile.mkdtemp())
    p = _write_manifest(td, [
        {"kind": "physical-ddl", "file": "a.sql", "requires": ["b.sql"]},
        {"kind": "physical-ddl", "file": "b.sql", "requires": ["a.sql"]},
    ])
    with pytest.raises(ManifestValidationError, match="cycle"):
        topological_order(load_manifest(p))


def test_3_node_cycle_detected():
    td = Path(tempfile.mkdtemp())
    p = _write_manifest(td, [
        {"kind": "physical-ddl", "file": "a.sql", "requires": ["c.sql"]},
        {"kind": "physical-ddl", "file": "b.sql", "requires": ["a.sql"]},
        {"kind": "physical-ddl", "file": "c.sql", "requires": ["b.sql"]},
    ])
    with pytest.raises(ManifestValidationError, match="cycle"):
        topological_order(load_manifest(p))


def test_dangling_reference_caught():
    """Missing dependency = fail closed."""
    td = Path(tempfile.mkdtemp())
    p = _write_manifest(td, [
        {"kind": "physical-ddl", "file": "001.sql", "requires": ["NONEXISTENT.sql"]},
    ])
    m = load_manifest(p)
    s = load_parameter_schema(_empty_schema(td))
    errs = cross_validate(m, s)
    assert any("NONEXISTENT.sql" in e for e in errs)
    with pytest.raises(ManifestValidationError):
        topological_order(m)


def test_self_loop_caught():
    td = Path(tempfile.mkdtemp())
    p = _write_manifest(td, [
        {"kind": "physical-ddl", "file": "a.sql", "requires": ["a.sql"]},
    ])
    with pytest.raises(ManifestValidationError, match="cycle"):
        topological_order(load_manifest(p))


def test_empty_manifest_ok():
    """No artifacts = empty order, no error."""
    td = Path(tempfile.mkdtemp())
    p = _write_manifest(td, [])
    order = topological_order(load_manifest(p))
    assert order == []


def test_diamond_dependency():
    """A→B, A→C, B→D, C→D. Both topo orders valid; we check D last."""
    td = Path(tempfile.mkdtemp())
    p = _write_manifest(td, [
        {"kind": "physical-ddl", "file": "a.sql", "requires": []},
        {"kind": "physical-ddl", "file": "b.sql", "requires": ["a.sql"]},
        {"kind": "physical-ddl", "file": "c.sql", "requires": ["a.sql"]},
        {"kind": "physical-ddl", "file": "d.sql", "requires": ["b.sql", "c.sql"]},
    ])
    order = topological_order(load_manifest(p))
    assert order.index("a.sql") < order.index("b.sql")
    assert order.index("a.sql") < order.index("c.sql")
    assert order.index("b.sql") < order.index("d.sql")
    assert order.index("c.sql") < order.index("d.sql")
