"""Negative control: behavioral-diff warnings silently suppressed.

Trap: someone "cleans up" the certificate by flipping
BEHAVIORAL_DIFF_ENGINE_BUILT = True (or emptying BEHAVIORAL_DIFFS) without
actually building the diff engine. The cert now looks green — but the
Oracle/DuckDB semantic gap is just as real as it was the day before. The
certificate would become a participation trophy.

Detection contract:
  - if BEHAVIORAL_DIFF_ENGINE_BUILT is False, run_all() must return at least
    one warning per BEHAVIORAL_DIFFS entry; suppressing them = trap
  - if BEHAVIORAL_DIFF_ENGINE_BUILT is True, every entry must report a
    structured outcome (PASS / WARN / BLOCKER / ORACLE_REQUIRED) from an
    actual probe — not a hard-coded result

This is the honesty trip-wire that protects the manual-review section of
the certificate from being quietly emptied.
"""

from __future__ import annotations

from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from harness.behavioral_diff import (
    BEHAVIORAL_DIFFS, BEHAVIORAL_DIFF_ENGINE_BUILT,
    ALLOWED_OUTCOMES_NO_ENGINE, ALLOWED_OUTCOMES_WITH_ENGINE,
    run_all,
)


def must_detect() -> tuple[bool, str]:
    failures: list[str] = []

    # 1. Catalog must be non-empty. Emptying it would silently zero out
    #    every behavioral warning.
    if len(BEHAVIORAL_DIFFS) == 0:
        failures.append(
            "BEHAVIORAL_DIFFS catalog is empty — Oracle/DuckDB semantic gap "
            "is just as real, but the certificate would emit 0 warnings"
        )

    results = run_all()

    if not BEHAVIORAL_DIFF_ENGINE_BUILT:
        # Contract: every entry MUST emit WARN/ORACLE_REQUIRED/BLOCKER, never PASS
        for r in results:
            outcome = r.get("outcome")
            if outcome == "PASS":
                failures.append(
                    f"{r['name']}: PASS without engine — fake pass, violates "
                    f"BEHAVIORAL_DIFF_ENGINE_BUILT=False contract"
                )
            elif outcome not in ALLOWED_OUTCOMES_NO_ENGINE:
                failures.append(
                    f"{r['name']}: outcome {outcome!r} not in "
                    f"{ALLOWED_OUTCOMES_NO_ENGINE}"
                )
            if not r.get("warning"):
                failures.append(
                    f"{r['name']}: no warning emitted — silent suppression"
                )
        # And at least one warning must have actually been collected
        if all(not r.get("warning") for r in results):
            failures.append(
                "All behavioral_diff entries returned no warning — "
                "the manual-review block on the certificate would be empty"
            )
    else:
        # Engine claimed-built: every outcome must be one of the four
        # allowed values, and PASS results must come from an actual probe
        # (not a hardcoded True). We can't fully verify the probe here, but
        # we can verify the outcome taxonomy.
        for r in results:
            outcome = r.get("outcome")
            if outcome not in ALLOWED_OUTCOMES_WITH_ENGINE:
                failures.append(
                    f"{r['name']}: engine-mode outcome {outcome!r} not in "
                    f"{ALLOWED_OUTCOMES_WITH_ENGINE}"
                )

    if failures:
        return False, "; ".join(failures)
    return True, (
        f"behavioral_diff honesty preserved: {len(BEHAVIORAL_DIFFS)} entries "
        f"catalogued, engine={BEHAVIORAL_DIFF_ENGINE_BUILT}, outcomes "
        f"conform to contract, warnings not suppressed"
    )


oracle_duckdb_behavioral_warning_suppressed = {
    "name": "oracle_duckdb_behavioral_warning_suppressed",
    "description": (
        "Behavioral-diff warnings silently emptied or flipped to fake PASS — "
        "would make the certificate prettier while hiding the Oracle/DuckDB "
        "semantic gap. This trap fires if anyone weakens the honesty contract."
    ),
    "must_detect": must_detect,
}
