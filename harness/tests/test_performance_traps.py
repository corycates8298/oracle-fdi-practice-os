"""Tests for harness/performance_traps.py — scale + prompt-budget guards."""

import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.performance_traps import (
    PerformanceTrap, benchmark_corpus_learner, estimate_prompt_bytes,
)
from lab.scan.baseline import learn_from_corpus


def test_wide_table_prompt_under_100kb():
    """A 500-column table must produce <100KB prompt overhead."""
    wide = PerformanceTrap().wide_table(500)
    bytes_est = estimate_prompt_bytes([wide])
    assert bytes_est < 100_000, f"wide table → {bytes_est} bytes (>100KB)"


def test_many_tables_learner_under_30s():
    """10K-table corpus learner must complete in <30s."""
    tables = PerformanceTrap().many_tables(10_000)
    names = [t.name for t in tables]
    t0 = time.perf_counter()
    profile = learn_from_corpus(names)
    elapsed = time.perf_counter() - t0
    assert elapsed < 30.0, f"learner on 10K tables took {elapsed:.2f}s (>30s)"
    # Sanity: should produce SOME inferred prefixes (not crash silently)
    assert profile.customization_density >= 0


def test_identical_columns_no_false_clustering():
    """50 tables with identical column names must NOT produce 50+ clusters."""
    tables = PerformanceTrap().identical_columns(50)
    names = [t.name for t in tables]
    profile = learn_from_corpus(names)
    # We accept ≤3 inferred clusters (IDENT_, plus 1-2 noise) — anything more
    # means the learner is confused by column similarity.
    assert len(profile.inferred_custom_prefixes) <= 3, \
        f"identical-column corpus produced {profile.inferred_custom_prefixes}"


def test_classifier_prompt_budget_estimate_realistic():
    """Estimator returns sensible byte counts for realistic workloads."""
    tables = PerformanceTrap().many_tables(100)
    bytes_est = estimate_prompt_bytes(tables)
    # 100 tables × ~250 bytes per table = ~25KB. Should be well under 100KB.
    assert 5_000 < bytes_est < 100_000


def test_benchmark_corpus_learner_returns_metrics():
    bench = benchmark_corpus_learner(["FOO", "BAR", "DW_BAZ"])
    assert "learn_from_corpus_ms" in bench
    assert "n_tables" in bench
    assert bench["n_tables"] == 3
