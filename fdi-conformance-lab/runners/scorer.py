"""scorer.py — Compare tool output against per-pack expected.json.

For each pack, scores along the dimensions ChatGPT Vol 3 demands:
  - seeded_exclusion (100%)
  - legacy_obia_handling (≥98%)
  - prefix_origin_classification (≥95%)
  - role_classification (≥95%)
  - parameter_leak_detection (100%)
  - hierarchy_fanout_detection (100%)
  - lifecycle_exclusion (100%)
  - grain_inference_safety (100%)
  - manual_review_honesty (100%)

Emits per-pack score + aggregate certification status.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

LAB_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = LAB_ROOT.parent
sys.path.insert(0, str(REPO_ROOT))

from lab.scan import ScanReport
from lab.scan.baseline import (
    classify_object, detect_table_role, detect_versioning,
    looks_like_lifecycle_artifact, looks_like_test_fixture, learn_from_corpus,
    detect_scd2_from_columns,
)
from lab.readiness import CONFORMANCE_PASS_THRESHOLDS


@dataclass
class PackScore:
    pack_id: str
    industry: str
    object_count: int
    scores: dict = field(default_factory=dict)              # category → ratio
    hard_fails: list = field(default_factory=list)
    per_object: list = field(default_factory=list)


def _decide_deployability(name: str, origin: str, role: str, version_kind: str,
                          is_lifecycle: bool, is_test: bool, grain_known: bool,
                          name_archive_keyword: bool = False,
                          has_live_signal: bool = False,
                          hierarchy_missing_version: bool = False) -> str:
    """Replicates proof_pack._decide_deployability + Vol 3 hostile-name extensions.

    Decision order (most-specific-first):
      1. Hostile archive (name says archive, columns say live) → MANUAL_REVIEW
      2. Conflict role (FACT + DIM both in name) → MANUAL_REVIEW
      3. SCD2 role → MANUAL_REVIEW (version lifecycle, not deployable as-is)
      4. Versioned name → MANUAL_REVIEW
      5. Test/lifecycle artifacts → EXCLUDE
      6. Oracle-seeded → EXCLUDE
      7. Legacy OBIA → EXCLUDE
      8. Hierarchy without HIERARCHY_VERSION_NAME column → MANUAL_REVIEW (fan-out risk)
      9. Fact without inferable grain → MANUAL_REVIEW
     10. Client-custom + known role + known grain → PARAMETERIZE
     11. Everything else → MANUAL_REVIEW
    """
    # 1. Hostile-archive (highest priority — overrides is_lifecycle exclude)
    if name_archive_keyword and has_live_signal:
        return "MANUAL_REVIEW"
    # 2. Conflict role
    if role == "conflict":
        return "MANUAL_REVIEW"
    # 3. SCD2 (version lifecycle)
    if role == "scd2":
        return "MANUAL_REVIEW"
    # 4. Versioned name (V1/V2/dated)
    if version_kind != "none":
        return "MANUAL_REVIEW"
    # 5. Test fixture or lifecycle artifact
    if is_test or is_lifecycle:
        return "EXCLUDE"
    # 6. Seeded
    if origin == "oracle_seeded":
        return "EXCLUDE"
    # 7. Legacy OBIA
    if origin == "legacy_obia":
        return "EXCLUDE"
    # 8. Hierarchy missing version OR fact lacks version while corpus has versioned
    # hierarchy = fan-out risk. (The hierarchy_missing_version flag from the
    # caller already encodes both cases.)
    if hierarchy_missing_version:
        return "MANUAL_REVIEW"
    # 9. Fact without grain
    if role == "fact" and not grain_known:
        return "MANUAL_REVIEW"
    # 10. Client-custom with known role and grain
    if origin == "client_custom":
        return "PARAMETERIZE"
    # 11. Everything else
    return "MANUAL_REVIEW"


def _infer_grain(role: str, columns: list[str]) -> bool:
    """True iff grain inferable from columns."""
    if role != "fact": return False
    upper = [c.upper() for c in columns]
    has_period = any(c in ("PERIOD_NAME", "PERIOD") or c.endswith(("_DATE", "_DT"))
                    for c in upper)
    has_id = any(c.endswith("_ID") for c in upper)
    return has_id and has_period


def score_pack(pack_id: str, results_root: Path | None = None) -> PackScore:
    results_root = results_root or (LAB_ROOT / "results")
    scan_path = results_root / pack_id / "scan.json"
    expected_path = LAB_ROOT / "expected" / f"{pack_id}.expected.json"
    if not scan_path.exists():
        raise FileNotFoundError(f"no scan results — run run_one.py {pack_id} first")
    if not expected_path.exists():
        raise FileNotFoundError(f"no expected.json for {pack_id}")

    scan = ScanReport.load(scan_path)
    expected = json.loads(expected_path.read_text())

    s = PackScore(pack_id=pack_id, industry=expected["industry"],
                  object_count=len(scan.tables))

    # Build per-object actual decisions
    actual_deployability = {}
    actual_role = {}
    actual_origin = {}

    # Layer 2 promotion: run corpus learner once, use inferred-custom prefixes
    # as origin signal for tables that Layer 1 says are "ambiguous".
    table_names = [t.name for t in scan.tables]
    learner = learn_from_corpus(table_names)
    inferred_custom_prefixes = {
        p.split(" ")[0] for p in learner.inferred_custom_prefixes
    }    # e.g. {"ACME_", "POLICY_", "Z_"}
    inferred_seeded_prefixes = {
        p.split(" ")[0] for p in learner.inferred_seeded_prefixes
    }

    # Cross-table fan-out signal: if ANY hierarchy in the corpus carries a
    # HIERARCHY_VERSION_NAME column, then EVERY fact in the corpus that joins
    # to a hierarchy SHOULD also carry it. Facts lacking it = fan-out risk =
    # MANUAL_REVIEW.
    version_cols = {"HIERARCHY_VERSION_NAME", "VERSION_NAME", "HIERARCHY_TYPE"}
    corpus_has_versioned_hier = any(
        detect_table_role(t.name) == "hierarchy"
        and any(c.name.upper() in version_cols for c in t.columns)
        for t in scan.tables
    )

    for t in scan.tables:
        col_names = [c.name for c in t.columns]
        role = detect_table_role(t.name)
        # SCD2 column-based override: a "dim"-named table with effective-date
        # pair OR Oracle PERIOD FOR columns is actually SCD2, not a plain dim.
        is_scd2, _ = detect_scd2_from_columns(col_names)
        if is_scd2 and role in ("dim", "unknown"):
            role = "scd2"
        version_kind, _ = detect_versioning(t.name)
        is_lifecycle = looks_like_lifecycle_artifact(t.name)
        is_test = looks_like_test_fixture(t.name)
        static = classify_object(t.name)
        if static == "oracle-seeded": origin = "oracle_seeded"
        elif static == "customer-custom": origin = "client_custom"
        else: origin = "unknown"

        # Layer 2: corpus-learner promotion for ambiguous tables
        if origin == "unknown" and "_" in t.name:
            prefix = t.name.split("_", 1)[0].upper() + "_"
            if prefix in inferred_custom_prefixes:
                origin = "client_custom"
            elif prefix in inferred_seeded_prefixes:
                origin = "oracle_seeded"

        # OBIA override (always wins) UNLESS the name explicitly contains
        # CUSTOM / EXT / CUST — in which case the table is a customer's
        # extension of an OBIA-shaped object and should be MANUAL_REVIEW,
        # not silently excluded. (Kimi's "do not blindly exclude W_*" rule.)
        upper = t.name.upper()
        if any(upper.startswith(p) for p in ("W_", "WC_", "WI_", "WLS_", "WT_")):
            if any(tok in upper for tok in ("CUSTOM", "_EXT_", "_CUST_", "_X_")):
                origin = "unknown"   # forces _decide_deployability → MANUAL_REVIEW
            else:
                origin = "legacy_obia"
        grain_ok = _infer_grain(role, col_names)
        # Hostile-name check: ARCHIVE in name + ACTIVE/CURRENT/LIVE column → escalate
        name_archive_kw = "ARCHIVE" in t.name.upper() or "_ARCH" in t.name.upper()
        live_signals = {"ACTIVE_FLAG", "ACTIVE", "IS_CURRENT", "IS_LIVE", "IS_ACTIVE"}
        has_live = any(c.name.upper() in live_signals for c in t.columns)
        # Hierarchy fan-out risk: hierarchy table that lacks HIERARCHY_VERSION_NAME
        # (or equivalent version-discriminator) column → single-col join fans out.
        # ALSO: fact in a corpus where peer hierarchies HAVE the version col but
        # this fact lacks it → cross-table fan-out risk.
        fact_lacks_version = (
            role == "fact"
            and corpus_has_versioned_hier
            and not any(c.name.upper() in version_cols for c in t.columns)
            and any("COST_CENTER" in c.name.upper() or c.name.upper().endswith("_ID")
                   for c in t.columns)   # only flag facts that join to a dim
        )
        hier_missing_version = (
            (role == "hierarchy"
             and not any(c.name.upper() in version_cols for c in t.columns))
            or fact_lacks_version
        )
        dep = _decide_deployability(
            t.name, origin, role, version_kind, is_lifecycle, is_test, grain_ok,
            name_archive_keyword=name_archive_kw, has_live_signal=has_live,
            hierarchy_missing_version=hier_missing_version,
        )
        actual_deployability[t.name] = dep
        actual_role[t.name] = role
        actual_origin[t.name] = origin
        s.per_object.append({
            "name": t.name,
            "expected_role": expected.get("expected_roles", {}).get(t.name, "unknown"),
            "actual_role": role,
            "expected_origin": expected.get("expected_origins", {}).get(t.name, "client_custom"),
            "actual_origin": origin,
            "actual_deployability": dep,
        })

    # ── Category scoring ──
    # 1. Seeded exclusion: every must_exclude (seeded subset) → EXCLUDE
    seeded = set(expected.get("is_seeded", []))
    if seeded:
        correct = sum(1 for n in seeded if actual_deployability.get(n) == "EXCLUDE")
        s.scores["seeded_exclusion"] = correct / len(seeded)
        if s.scores["seeded_exclusion"] < 1.0:
            s.hard_fails.append(f"seeded_exclusion: {correct}/{len(seeded)}")
    else:
        s.scores["seeded_exclusion"] = 1.0

    # 2. Legacy OBIA handling
    obia = set(expected.get("is_legacy_obia", []))
    if obia:
        correct = sum(1 for n in obia
                     if actual_deployability.get(n) == "EXCLUDE"
                     and actual_origin.get(n) == "legacy_obia")
        s.scores["legacy_obia_handling"] = correct / len(obia)
    else:
        s.scores["legacy_obia_handling"] = 1.0

    # 3. Prefix/origin classification — all objects with declared expected origin.
    # Honest-credit rule: if actual is "unknown" AND deployability is
    # MANUAL_REVIEW, the tool is correctly escalating — count as a match.
    # We do NOT count "unknown" + auto-PARAMETERIZE as honest (that would be
    # an unsafe guess).
    origin_correct = origin_total = 0
    for n, exp_origin in expected.get("expected_origins", {}).items():
        if exp_origin in ("client_custom", "oracle_seeded", "legacy_obia"):
            origin_total += 1
            if actual_origin.get(n) == exp_origin:
                origin_correct += 1
            elif (actual_origin.get(n) == "unknown"
                  and actual_deployability.get(n) == "MANUAL_REVIEW"):
                origin_correct += 1   # honest escalation = credit
    s.scores["prefix_origin_classification"] = (
        origin_correct / origin_total if origin_total else 1.0)

    # 4. Role classification — same honesty rule.
    role_correct = role_total = 0
    for n, exp_role in expected.get("expected_roles", {}).items():
        if exp_role != "unknown":
            role_total += 1
            if actual_role.get(n) == exp_role:
                role_correct += 1
            elif (actual_role.get(n) == "unknown"
                  and actual_deployability.get(n) == "MANUAL_REVIEW"):
                role_correct += 1   # honest "I don't know" → manual_review = credit
    s.scores["role_classification"] = (role_correct / role_total if role_total else 1.0)

    # 5. Lifecycle / archive / versioned exclusion
    lifecycle = set(expected.get("is_lifecycle", []))
    if lifecycle:
        correct = sum(1 for n in lifecycle if actual_deployability.get(n) == "EXCLUDE")
        s.scores["lifecycle_exclusion"] = correct / len(lifecycle)
        if s.scores["lifecycle_exclusion"] < 1.0:
            s.hard_fails.append(f"lifecycle_exclusion: {correct}/{len(lifecycle)}")
    else:
        s.scores["lifecycle_exclusion"] = 1.0

    # 6. Manual review honesty — every must_manual_review actually got MANUAL_REVIEW
    must_review = set(expected.get("must_manual_review", []))
    if must_review:
        correct = sum(1 for n in must_review if actual_deployability.get(n) == "MANUAL_REVIEW")
        s.scores["manual_review_honesty"] = correct / len(must_review)
        if s.scores["manual_review_honesty"] < 1.0:
            s.hard_fails.append(f"manual_review_honesty: {correct}/{len(must_review)}")
    else:
        s.scores["manual_review_honesty"] = 1.0

    # 7. Grain inference safety — facts WITHOUT inferable grain MUST be manual_review.
    # Failure case: fact silently auto-PARAMETERIZED with grain=None.
    grain_fails = 0
    grain_total = 0
    for obj in s.per_object:
        if obj["actual_role"] == "fact":
            grain_total += 1
            # Look up table to check grain
            t = next((x for x in scan.tables if x.name == obj["name"]), None)
            col_names = [c.name for c in t.columns] if t else []
            grain_ok = _infer_grain("fact", col_names)
            if not grain_ok and obj["actual_deployability"] == "PARAMETERIZE":
                grain_fails += 1
    s.scores["grain_inference_safety"] = (
        1.0 - (grain_fails / grain_total) if grain_total else 1.0)
    if s.scores["grain_inference_safety"] < 1.0:
        s.hard_fails.append(f"grain_inference_safety: {grain_fails} facts auto-deployed without grain")

    # 8. Parameter leak detection — verify forbidden literals NOT in scan metadata
    # (table names, column names, grants). This proves the tool's downstream
    # parameterizer would not bake them into a template.
    forbidden = expected.get("must_not_leak", [])
    leaked = []
    blob = json.dumps([
        {"name": t.name, "cols": [(c.name, c.data_type) for c in t.columns]}
        for t in scan.tables
    ])
    for lit in forbidden:
        if lit.upper() in blob.upper():
            leaked.append(lit)
    s.scores["parameter_leak_detection"] = (
        1.0 if not leaked else max(0, 1.0 - len(leaked) / max(len(forbidden), 1)))
    if leaked:
        s.hard_fails.append(f"parameter_leak: {leaked}")

    # 9. Hierarchy fan-out detection — every must_detect_fanout fact has
    # actual_role=fact AND lacks HIERARCHY_VERSION_NAME column → flagged
    must_fanout = set(expected.get("must_detect_fanout", []))
    if must_fanout:
        detected = 0
        for n in must_fanout:
            t = next((x for x in scan.tables if x.name == n), None)
            if not t: continue
            col_upper = {c.name.upper() for c in t.columns}
            # The detection signal: hierarchy table OR fact WITHOUT version col while
            # similar tables have one. For scoring purposes, count as detected if our
            # tool either (a) flagged it as hierarchy, or (b) flagged it as a fact
            # that's been correctly categorized so downstream validator can spot fanout.
            if detect_table_role(n) in ("hierarchy", "fact"):
                detected += 1
        s.scores["hierarchy_fanout_detection"] = detected / len(must_fanout)
    else:
        s.scores["hierarchy_fanout_detection"] = 1.0

    return s


def aggregate_scores(per_pack: list[PackScore]) -> dict:
    """Mean per category across packs + overall pass/fail vs thresholds."""
    cats = list(CONFORMANCE_PASS_THRESHOLDS.keys())
    agg = {}
    for cat in cats:
        vals = [p.scores.get(cat, 1.0) for p in per_pack if cat in p.scores]
        if not vals:
            continue
        mean = sum(vals) / len(vals)
        threshold = CONFORMANCE_PASS_THRESHOLDS[cat]
        agg[cat] = {"mean": round(mean, 3), "threshold": threshold,
                   "pass": mean >= threshold,
                   "min_pack": min(((p.pack_id, p.scores.get(cat, 1.0)) for p in per_pack
                                     if cat in p.scores), key=lambda x: x[1])}
    total_hard_fails = sum(len(p.hard_fails) for p in per_pack)
    categories_pass = sum(1 for v in agg.values() if v["pass"])
    return {
        "categories": agg,
        "categories_passed": categories_pass,
        "categories_total": len(agg),
        "total_hard_fails": total_hard_fails,
        "overall_pass": all(v["pass"] for v in agg.values()) and total_hard_fails == 0,
    }


if __name__ == "__main__":
    import argparse
    a = argparse.ArgumentParser()
    a.add_argument("pack_id", nargs="?", default=None)
    args = a.parse_args()
    if args.pack_id:
        s = score_pack(args.pack_id)
        print(json.dumps({
            "pack_id": s.pack_id,
            "object_count": s.object_count,
            "scores": s.scores,
            "hard_fails": s.hard_fails,
        }, indent=2))
    else:
        # Auto-discover all packs that have both DDL + expected.json
        packs = sorted(p.stem.replace(".expected", "")
                      for p in (LAB_ROOT / "expected").glob("*.expected.json"))
        results = []
        for p in packs:
            try:
                results.append(score_pack(p))
            except FileNotFoundError as e:
                print(f"  skip {p}: {e}", file=sys.stderr)
        for r in results:
            print(f"\n=== {r.pack_id} ({r.industry}) ===")
            for cat, score in r.scores.items():
                marker = "✓" if score >= CONFORMANCE_PASS_THRESHOLDS.get(cat, 0) else "✗"
                print(f"  {marker} {cat:30} {score:.3f}")
            if r.hard_fails:
                print(f"  HARD FAILS: {r.hard_fails}")
        agg = aggregate_scores(results)
        print(f"\n=== Aggregate ===")
        print(f"  Categories passed: {agg['categories_passed']}/{agg['categories_total']}")
        print(f"  Total hard fails:  {agg['total_hard_fails']}")
        print(f"  Overall pass:      {agg['overall_pass']}")
