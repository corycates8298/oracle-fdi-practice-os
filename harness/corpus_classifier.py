"""corpus_classifier.py — Structured corpus classification with status semantics.

For the conformance harness, we need a classify-corpus operation that returns:
  - status: 'complete' | 'partial' | 'timeout_graceful' | 'crash'
  - classified_count: number of CONFIDENT (non-ambiguous) classifications
  - ambiguous_count: number of objects punted to manual review
  - elapsed_ms
  - failures: any per-object exceptions

The existing scanner.scan_tenant() returns a ScanReport but doesn't model
graceful timeout vs partial completion. This wrapper adds those semantics
without changing the scanner.
"""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab.connectors.base import TableMeta
from lab.scan.baseline import classify_object, learn_from_corpus


Status = Literal["complete", "partial", "timeout_graceful", "crash"]


@dataclass
class CorpusClassificationResult:
    status: Status
    total: int = 0
    classified_count: int = 0       # 'oracle-seeded' or 'customer-custom' (confident)
    ambiguous_count: int = 0
    elapsed_ms: float = 0.0
    failures: list = field(default_factory=list)
    per_object: dict = field(default_factory=dict)


def classify_corpus(tables: list[TableMeta], timeout_ms: int = 30_000) -> CorpusClassificationResult:
    """Classify every table with a wall-clock budget.

    - Returns 'complete' if all tables classified within budget
    - Returns 'partial' if some tables classified but budget exhausted
    - Returns 'timeout_graceful' if zero progress within budget
    - Returns 'crash' if an unhandled exception propagated
    """
    r = CorpusClassificationResult(status="complete", total=len(tables))
    start = time.perf_counter()
    deadline_s = start + (timeout_ms / 1000.0)

    try:
        for t in tables:
            now = time.perf_counter()
            if now > deadline_s:
                # Budget exhausted before we finished — choose partial vs graceful
                if r.classified_count == 0 and r.ambiguous_count == 0:
                    r.status = "timeout_graceful"
                else:
                    r.status = "partial"
                break
            try:
                cls = classify_object(t.name)
                r.per_object[t.name] = cls
                if cls in ("oracle-seeded", "customer-custom"):
                    r.classified_count += 1
                else:
                    r.ambiguous_count += 1
            except Exception as e:
                r.failures.append({"table": t.name, "error": str(e)})
        # If we get here without breaking, status stays 'complete'
    except Exception as e:
        r.status = "crash"
        r.failures.append({"top_level": str(e)})

    r.elapsed_ms = (time.perf_counter() - start) * 1000.0
    return r
