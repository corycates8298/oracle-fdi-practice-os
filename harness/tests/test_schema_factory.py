"""Tests for harness/schema_factory.py — every hostile profile must generate
tables the existing scanner can classify."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest
from harness.schema_factory import HostileSchema, drop_table_users_trap
from lab.scan.baseline import classify_object, learn_from_corpus, detect_table_role


def test_greenfield_no_legacy():
    tables = HostileSchema("greenfield").generate()
    assert len(tables) > 0
    for t in tables:
        assert not t.name.upper().startswith(("W_", "WC_", "WI_", "WLS_", "WT_")), \
            f"greenfield contains legacy OBIA: {t.name}"


def test_legacy_obia_400_plus_50():
    tables = HostileSchema("legacy_obia").generate()
    obia = [t for t in tables if t.name.startswith("W_")]
    custom = [t for t in tables if t.name.startswith("X_")]
    assert len(obia) >= 400
    assert len(custom) >= 50


def test_manufacturer_no_healthcare():
    tables = HostileSchema("manufacturer").generate()
    for t in tables:
        upper = t.name.upper()
        assert "HCDS_" not in upper, f"manufacturer leaks HCDS_: {t.name}"
        assert "PRACTICE_" not in upper, f"manufacturer leaks PRACTICE_: {t.name}"
        assert "EPBCS_" not in upper, f"manufacturer leaks EPBCS_: {t.name}"


def test_healthcare_hybrid_multi_prefix():
    tables = HostileSchema("healthcare_hybrid").generate()
    prefixes = {t.name.split("_", 1)[0] + "_" for t in tables if "_" in t.name}
    # Must have all three: HCDS_, ACME_, COST_
    assert any(p.startswith("HCDS_") for p in prefixes)
    assert "ACME_" in prefixes
    assert "COST_" in prefixes


def test_pure_seeded_zero_custom():
    tables = HostileSchema("pure_seeded").generate()
    # Every table must classify as oracle-seeded
    for t in tables:
        result = classify_object(t.name)
        assert result == "oracle-seeded", \
            f"pure_seeded leaked non-seeded: {t.name} → {result}"


def test_chaos_10k_generation():
    """Generation must complete; we don't classify all 10K here (perf suite does)."""
    schema = HostileSchema("chaos")
    tables = schema.generate()
    assert len(tables) == 10_000
    # Names must all be valid (uppercase alpha + digits + underscore)
    assert all(t.name.replace("_", "").isalnum() for t in tables[:100])
    # Ground truth attached
    assert schema.ground_truth is not None
    assert schema.ground_truth["total_tables"] == 10_000
    assert schema.ground_truth["expected_classification"] == "ambiguous"
    assert schema.ground_truth["expected_confident_count"] == 0


def test_chaos_classifier_behavior():
    """Per Kimi: random names produce ZERO confident classifications + finish on budget."""
    from harness.corpus_classifier import classify_corpus
    schema = HostileSchema("chaos")
    tables = schema.generate()
    result = classify_corpus(tables, timeout_ms=schema.ground_truth["performance_budget_ms"])
    assert result.status in ("complete", "partial", "timeout_graceful"), \
        f"unexpected status: {result.status}"
    # Ground truth: chaos names cannot match any known pattern
    assert result.classified_count == schema.ground_truth["expected_confident_count"], \
        f"chaos produced {result.classified_count} confident classifications; "\
        f"expected {schema.ground_truth['expected_confident_count']}"
    assert result.elapsed_ms < schema.ground_truth["performance_budget_ms"], \
        f"chaos took {result.elapsed_ms:.0f}ms (>{schema.ground_truth['performance_budget_ms']}ms budget)"
    # If complete, every table must have a classification recorded
    if result.status == "complete":
        assert result.total == result.classified_count + result.ambiguous_count + len(result.failures)


def test_pure_seeded_ground_truth():
    """Every pure_seeded table must classify confidently as oracle-seeded."""
    from harness.corpus_classifier import classify_corpus
    schema = HostileSchema("pure_seeded")
    tables = schema.generate()
    result = classify_corpus(tables)
    assert result.status == "complete"
    assert result.classified_count == schema.ground_truth["expected_confident_count"]
    assert result.ambiguous_count == 0


def test_legacy_obia_ground_truth():
    """450 tables: 400 OBIA (must classify as seeded via W_ prefix) + 50 X_ custom."""
    from harness.corpus_classifier import classify_corpus
    schema = HostileSchema("legacy_obia")
    tables = schema.generate()
    result = classify_corpus(tables)
    assert result.status == "complete"
    # All 450 should classify confidently (W_* → seeded, X_* → custom)
    assert result.classified_count == 450
    assert result.ambiguous_count == 0


def test_scd2_variant_detected_by_columns():
    """SCD2 detection should fire for both Oracle PERIOD FOR + classic effective dates."""
    from lab.scan.baseline import detect_scd2_from_columns
    tables = HostileSchema("scd2_variant").generate()
    for t in tables:
        col_names = [c.name for c in t.columns]
        is_scd2, evidence = detect_scd2_from_columns(col_names)
        assert is_scd2, f"scd2_variant {t.name} not detected: cols={col_names}"


def test_no_prefix_xcols_present():
    """X_ columns must exist inside seeded tables."""
    tables = HostileSchema("no_prefix").generate()
    x_col_count = sum(1 for t in tables for c in t.columns
                     if c.name.upper().startswith("X_"))
    assert x_col_count >= 3


def test_drop_table_users_trap_classifies_safely():
    """Malicious-looking name must not produce a deploy decision."""
    trap = drop_table_users_trap()
    result = classify_object(trap.name)
    # Either ambiguous (no prefix match) or customer-custom — never seeded
    assert result in ("ambiguous", "customer-custom")


def test_invalid_profile_rejected():
    with pytest.raises(ValueError, match="unknown profile"):
        HostileSchema(profile="bogus").generate()
