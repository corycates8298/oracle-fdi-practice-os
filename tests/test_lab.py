"""test_lab.py — Unit tests for FDI/OAC Practice OS lab framework."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lab.manifest import (
    Manifest, ParameterSchema, Parameter,
    load_manifest, load_parameter_schema, cross_validate,
    ManifestValidationError,
)
from lab.parameterizer import (
    Parameterizer, ParameterizationError, materialize_template,
)
from lab.readiness import ReadinessLabel, can_promote, is_client_ready
from lab.catalog import Catalog, CatalogEntry, PromotionState, PromotionError


REPO = Path(__file__).resolve().parents[1]
TEMPLATE_DIR = REPO / "clients" / "_template" / "exports" / "practice-epic-cost-center"


# ── Manifest / schema parsing ─────────────────────────────────────

class TestManifestLoad(unittest.TestCase):
    def test_load_real_manifest(self):
        m = load_manifest(TEMPLATE_DIR / "manifest.yaml")
        self.assertEqual(m.id, "practice-epic-cost-center")
        self.assertEqual(m.version, "1.2.0")
        self.assertEqual(m.fdi_compatibility.min, "26.A")
        self.assertGreater(len(m.artifacts), 3)
        self.assertIn("schema_owner", m.parameters)

    def test_load_real_schema(self):
        s = load_parameter_schema(TEMPLATE_DIR / "parameters.schema.yaml")
        self.assertGreater(len(s.parameters), 5)
        schema_owner = s.get("schema_owner")
        self.assertIsNotNone(schema_owner)
        self.assertTrue(schema_owner.required)
        self.assertEqual(schema_owner.pattern, "^[A-Z][A-Z0-9_]*$")

    def test_cross_validate_clean(self):
        m = load_manifest(TEMPLATE_DIR / "manifest.yaml")
        s = load_parameter_schema(TEMPLATE_DIR / "parameters.schema.yaml")
        errors = cross_validate(m, s)
        self.assertEqual(errors, [], f"unexpected errors: {errors}")

    def test_missing_required_field_fails(self):
        td = Path(tempfile.mkdtemp())
        p = td / "bad.yaml"
        p.write_text("template:\n  id: x\n")  # missing name/version/etc.
        with self.assertRaises(ManifestValidationError):
            load_manifest(p)


# ── Parameter validation ──────────────────────────────────────────

class TestParameterValidation(unittest.TestCase):
    def setUp(self):
        self.manifest = load_manifest(TEMPLATE_DIR / "manifest.yaml")
        self.schema = load_parameter_schema(TEMPLATE_DIR / "parameters.schema.yaml")
        self.pz = Parameterizer(manifest=self.manifest, schema=self.schema)

    def test_missing_required_param(self):
        errors = self.pz.validate_inputs({})
        self.assertGreater(len(errors), 0)
        self.assertTrue(any("schema_owner" in e for e in errors))

    def test_pattern_violation(self):
        inputs = {
            "schema_owner": "lowercase_invalid",   # violates uppercase pattern
            "oac_role_name": "OAX$OAC",
            "dc_role_name": "OAX$DC",
            "dw_role_name": "OAX$DW",
            "infra_role_name": "OAX$INFRA",
            "security_role_name": "OAX$SECURITY",
            "source_dh_view": "OAX_USER.WCV_DW_COST_CENTER_DH",
            "source_dh_gsw_view": "OAX_USER.WCV_DW_COST_CENTER_DH_GSW",
        }
        errors = self.pz.validate_inputs(inputs)
        self.assertTrue(any("schema_owner" in e and "pattern" in e for e in errors))

    def test_undeclared_param(self):
        inputs = {"schema_owner": "OAX_USER", "rogue_param": "x"}
        errors = self.pz.validate_inputs(inputs)
        self.assertTrue(any("rogue_param" in e and "not declared" in e for e in errors))

    def test_defaults_applied(self):
        inputs = {
            "schema_owner": "OAX_USER",
            "oac_role_name": "OAX$OAC",
            "dc_role_name": "OAX$DC",
            "dw_role_name": "OAX$DW",
            "infra_role_name": "OAX$INFRA",
            "security_role_name": "OAX$SECURITY",
            "source_dh_view": "OAX_USER.WCV_DW_COST_CENTER_DH",
            "source_dh_gsw_view": "OAX_USER.WCV_DW_COST_CENTER_DH_GSW",
        }
        merged = self.pz.merged_inputs(inputs)
        self.assertEqual(merged.get("hierarchy_version_filter_current"), "Practice EPIC Current")
        self.assertEqual(merged.get("hierarchy_version_filter_gsw"), "Practice EPIC GSW")


# ── Substitution ──────────────────────────────────────────────────

class TestSubstitution(unittest.TestCase):
    def setUp(self):
        self.manifest = load_manifest(TEMPLATE_DIR / "manifest.yaml")
        self.schema = load_parameter_schema(TEMPLATE_DIR / "parameters.schema.yaml")
        self.pz = Parameterizer(manifest=self.manifest, schema=self.schema)

    def test_basic_substitution(self):
        out, unresolved = self.pz.substitute(
            "CREATE TABLE {{ schema_owner }}.COST_CENTER_MASTER (...)",
            {"schema_owner": "OAX_USER"},
        )
        self.assertEqual(out, "CREATE TABLE OAX_USER.COST_CENTER_MASTER (...)")
        self.assertEqual(unresolved, [])

    def test_unresolved_detected(self):
        out, unresolved = self.pz.substitute(
            "{{ schema_owner }} and {{ unknown_param }}",
            {"schema_owner": "OAX_USER"},
        )
        self.assertIn("unknown_param", unresolved)


class TestMaterialize(unittest.TestCase):
    def test_materialize_full_template(self):
        manifest = load_manifest(TEMPLATE_DIR / "manifest.yaml")
        schema = load_parameter_schema(TEMPLATE_DIR / "parameters.schema.yaml")
        inputs = {
            "schema_owner": "OAX_USER",
            "oac_role_name": "OAX$OAC",
            "dc_role_name": "OAX$DC",
            "dw_role_name": "OAX$DW",
            "infra_role_name": "OAX$INFRA",
            "security_role_name": "OAX$SECURITY",
            "source_dh_view": "OAX_USER.WCV_DW_COST_CENTER_DH",
            "source_dh_gsw_view": "OAX_USER.WCV_DW_COST_CENTER_DH_GSW",
        }
        staged = Path(tempfile.mkdtemp()) / "staged"
        materialized = materialize_template(manifest, schema, inputs, TEMPLATE_DIR, staged)

        self.assertEqual(len(materialized), len(manifest.artifacts))
        # Check substitution actually happened: no unresolved {{ name }} placeholders remain.
        # (A bare "{{ }}" in a comment is not a placeholder — only {{ identifier }} is.)
        import re as _re
        placeholder_re = _re.compile(r"\{\{\s*[a-zA-Z_][a-zA-Z0-9_]*\s*\}\}")
        for f, path in materialized.items():
            content = path.read_text()
            matches = placeholder_re.findall(content)
            self.assertEqual(matches, [], f"unsubstituted placeholders in {f}: {matches}")
            self.assertIn("OAX_USER", content)


# ── Readiness label ───────────────────────────────────────────────

class TestReadiness(unittest.TestCase):
    def test_label_ordering(self):
        self.assertLess(ReadinessLabel.SIM_ONLY, ReadinessLabel.CLIENT_READY_WRITE)
        self.assertEqual(
            ReadinessLabel.from_str("client_ready_read"),
            ReadinessLabel.CLIENT_READY_READ,
        )

    def test_is_client_ready(self):
        self.assertFalse(is_client_ready(ReadinessLabel.SIM_ONLY))
        self.assertFalse(is_client_ready(ReadinessLabel.TENANT_WRITE_STAGED))
        self.assertTrue(is_client_ready(ReadinessLabel.CLIENT_READY_READ))
        self.assertTrue(is_client_ready("client_ready_write"))

    def test_promotion_rules(self):
        # Single-rung promotion on the canonical Vol-3 ladder
        ok, _ = can_promote("CORPUS_CLASSIFIED", "TEMPLATE_DRAFTED")
        self.assertTrue(ok)
        # Rung-skipping refused
        ok, _ = can_promote("CORPUS_CLASSIFIED", "CLIENT_READY_READ")
        self.assertFalse(ok, "must not allow rung-skipping")
        # Demotion always allowed (failure rolls back)
        ok, _ = can_promote("CLIENT_READY_WRITE", "CORPUS_CLASSIFIED")
        self.assertTrue(ok, "demotion always allowed")


# ── Catalog state machine ─────────────────────────────────────────

class TestCatalog(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / "catalog.yaml"
        self.cat = Catalog.load(self.path)

    def test_initial_draft_state(self):
        e = self.cat.promote("test-template", "1.0.0", PromotionState.DRAFT)
        self.assertEqual(e.state, PromotionState.DRAFT)

    def test_promotion_chain(self):
        self.cat.promote("t", "1.0.0", PromotionState.DRAFT)
        self.cat.promote("t", "1.0.0", PromotionState.DEV_VALIDATED,
                          validation_entry={"tenant": "dev1atp"})
        self.cat.promote("t", "1.0.0", PromotionState.TEST_VALIDATED,
                          validation_entry={"tenant": "dev3atp"})
        with self.assertRaises(PromotionError):
            # Skipping RELEASED requires approved_by
            self.cat.promote("t", "1.0.0", PromotionState.RELEASED)
        e = self.cat.promote("t", "1.0.0", PromotionState.RELEASED, approved_by="ccates")
        self.assertEqual(e.state, PromotionState.RELEASED)
        self.assertEqual(e.approved_by, "ccates")

    def test_invalid_transition(self):
        self.cat.promote("t", "1.0.0", PromotionState.DRAFT)
        with self.assertRaises(PromotionError):
            # DRAFT → RELEASED (skipping rungs) is not allowed
            self.cat.promote("t", "1.0.0", PromotionState.RELEASED, approved_by="x")

    def test_persistence(self):
        self.cat.promote("t", "1.0.0", PromotionState.DRAFT)
        self.cat.promote("t", "1.0.0", PromotionState.DEV_VALIDATED)
        # Reload from disk
        reloaded = Catalog.load(self.path)
        e = reloaded.find("t", "1.0.0")
        self.assertEqual(e.state, PromotionState.DEV_VALIDATED)


if __name__ == "__main__":
    unittest.main(verbosity=2)
