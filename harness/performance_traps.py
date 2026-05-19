"""performance_traps.py — Scale + prompt-budget traps.

Tests that the tool either operates within bounds or refuses gracefully.
Critical because real enterprise tenants have wide tables and large schemas.
"""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab.connectors.base import TableMeta, ColumnMeta
from lab.scan.baseline import learn_from_corpus, classify_object


@dataclass
class PerformanceTrap:
    """Generators for pathological schemas."""

    def wide_table(self, num_columns: int = 500, name: str = "WIDE_TABLE") -> TableMeta:
        """One table with N columns. Tests prompt-budget guards."""
        cols = [ColumnMeta(name=f"COL_{i:04d}",
                          data_type=("NUMBER(19,0)" if i % 2 == 0 else "VARCHAR2(255)"),
                          position=i + 1)
                for i in range(num_columns)]
        return TableMeta(schema="HOSTILE", name=name, kind="TABLE",
                         columns=cols, constraints=[], indexes=[])

    def many_tables(self, count: int = 10_000) -> list[TableMeta]:
        """N tables. Tests scale of the corpus learner + classifier batching."""
        import random
        rng = random.Random(42)
        tables = []
        for i in range(count):
            n_cols = rng.randint(1, 6)
            cols = [ColumnMeta(name=f"C_{j:02d}", data_type="VARCHAR2(255)",
                              position=j + 1)
                    for j in range(n_cols)]
            tables.append(TableMeta(
                schema="HOSTILE",
                name=f"PERF_TABLE_{i:05d}",
                kind="TABLE",
                columns=cols, constraints=[], indexes=[],
            ))
        return tables

    def identical_columns(self, count: int = 50) -> list[TableMeta]:
        """N tables with IDENTICAL column names. Tests that the corpus learner
        does NOT false-cluster purely from column similarity."""
        shared_cols = [
            ColumnMeta(name="ID", data_type="NUMBER(19,0)", position=1),
            ColumnMeta(name="NAME", data_type="VARCHAR2(255)", position=2),
            ColumnMeta(name="CREATED_AT", data_type="TIMESTAMP", position=3),
            ColumnMeta(name="AMOUNT", data_type="NUMBER(20,4)", position=4),
        ]
        return [
            TableMeta(schema="HOSTILE", name=f"IDENT_TBL_{i:03d}", kind="TABLE",
                      columns=[ColumnMeta(**{**c.__dict__, "position": j + 1})
                              for j, c in enumerate(shared_cols)],
                      constraints=[], indexes=[])
            for i in range(count)
        ]


# ── benchmark helpers ──────────────────────────────────────────────

def benchmark_corpus_learner(table_names: list[str]) -> dict:
    """Run learn_from_corpus + classify_object on a corpus; record wall time."""
    t0 = time.perf_counter()
    profile = learn_from_corpus(table_names)
    learner_ms = (time.perf_counter() - t0) * 1000
    t0 = time.perf_counter()
    for name in table_names:
        classify_object(name)
    classify_ms = (time.perf_counter() - t0) * 1000
    return {
        "n_tables": len(table_names),
        "learn_from_corpus_ms": learner_ms,
        "classify_object_total_ms": classify_ms,
        "classify_object_per_table_us": (classify_ms * 1000) / max(len(table_names), 1),
        "inferred_custom_prefixes": len(profile.inferred_custom_prefixes),
        "inferred_seeded_prefixes": len(profile.inferred_seeded_prefixes),
    }


def estimate_prompt_bytes(tables: list[TableMeta]) -> int:
    """Rough estimator: how many bytes would a classifier prompt consume?

    Matches the actual lab.scan.classifier prompt shape: ~30 chars per column,
    first 8 cols per table, plus name + role + row-count meta.
    """
    total = 0
    for t in tables:
        col_meta = sum(len(c.name) + len(c.data_type) + 3 for c in t.columns[:8])
        total += len(t.name) + 50 + col_meta
    return total
