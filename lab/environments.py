"""environments.py — Per-environment parameter scoping.

Each Alithya engagement has dev / test / prod FDI tenants. Parameters
(connect strings, service names, schema owners) vary per environment.
Without explicit scoping, a consultant can copy a `params.yaml` from prod
to test and the test deploy will silently target the prod tenant.

This module enforces:
  - Parameter file path:  clients/<eng>/parameters/<template-id>.<env>.params.yaml
  - Loader resolves `<env>` and refuses to mix envs in one deploy.
  - A "promotion" between environments is explicit: load test params,
    diff against prod params, require human confirmation before apply.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:
    yaml = None


VALID_ENVIRONMENTS = ("dev", "test", "stage", "prod", "uat")
ENV_FILE_RE = re.compile(r"^(.+)\.(" + "|".join(VALID_ENVIRONMENTS) + r")\.params\.yaml$")


class EnvironmentParamError(Exception):
    """Raised when a params file is ambiguous, mis-scoped, or cross-pollinated."""


@dataclass
class EnvironmentParams:
    template_id: str
    environment: str               # 'dev' | 'test' | 'stage' | 'prod' | 'uat'
    engagement: str                # client slug e.g. 'tenant_alpha', 'tenant_bravo'
    parameters: dict[str, Any] = field(default_factory=dict)
    source_path: Path | None = None

    def __post_init__(self):
        if self.environment not in VALID_ENVIRONMENTS:
            raise EnvironmentParamError(
                f"environment {self.environment!r} not in allowed list {VALID_ENVIRONMENTS}"
            )


def load_env_params(path: str | Path) -> EnvironmentParams:
    """Load a params file. File name MUST match <template-id>.<env>.params.yaml.

    Path format: `clients/<engagement>/parameters/<template-id>.<env>.params.yaml`.
    Refuses files that don't match the pattern — forces consultants to be
    explicit about which environment they're targeting.
    """
    if yaml is None:
        raise RuntimeError("PyYAML required")
    p = Path(path).expanduser().resolve()
    m = ENV_FILE_RE.match(p.name)
    if not m:
        raise EnvironmentParamError(
            f"params filename {p.name!r} does not match required pattern "
            f"'<template-id>.<env>.params.yaml' where env in {VALID_ENVIRONMENTS}. "
            f"Rename to make environment explicit."
        )
    template_id, env = m.groups()
    # Engagement is the parent-of-parent (parameters/)
    if p.parent.name != "parameters":
        raise EnvironmentParamError(
            f"params file must live under .../<engagement>/parameters/, got {p}"
        )
    engagement = p.parent.parent.name

    data = yaml.safe_load(p.read_text()) or {}
    # Refuse stale env markers in the body itself
    if "environment" in data and data["environment"] != env:
        raise EnvironmentParamError(
            f"params file says environment={data['environment']!r} but filename says env={env!r}. "
            f"This is a cross-pollination risk — refuse to load."
        )
    return EnvironmentParams(
        template_id=template_id,
        environment=env,
        engagement=engagement,
        parameters=data.get("parameters", data),
        source_path=p,
    )


def diff_environments(a: EnvironmentParams, b: EnvironmentParams) -> dict:
    """Return parameter-level diff between two environments. Used before
    promoting params from one env to another to surface what changed.
    """
    if a.template_id != b.template_id:
        raise EnvironmentParamError(f"can't diff different templates: {a.template_id} vs {b.template_id}")
    if a.engagement != b.engagement:
        raise EnvironmentParamError(f"can't diff different engagements: {a.engagement} vs {b.engagement}")
    keys = set(a.parameters.keys()) | set(b.parameters.keys())
    diff = {}
    for k in sorted(keys):
        va, vb = a.parameters.get(k, "<MISSING>"), b.parameters.get(k, "<MISSING>")
        if va != vb:
            diff[k] = {"from_" + a.environment: va, "to_" + b.environment: vb}
    return diff


def refuse_cross_env_apply(intent_env: str, params: EnvironmentParams) -> None:
    """Pre-flight check — caller declares which env they're applying TO; we
    verify the params file matches. Refuses if they don't.

    Three-layer defense against env mix-up:
      Layer 1 — filename pattern enforces `<template-id>.<env>.params.yaml`
      Layer 2 — body 'environment' field (if present) must match filename
      Layer 3 — connect-string heuristic: if param values contain another
                env's marker (e.g. 'prodatp' in a 'dev' params file), refuse

    Honest residual gap: a consultant who renames a file AND scrubs all
    obvious env markers from the values can still leak prod data into dev.
    The right defense is RBAC at the DB level (separate creds per env).
    """
    if intent_env != params.environment:
        raise EnvironmentParamError(
            f"REFUSING APPLY: caller intends env={intent_env!r} but loaded params "
            f"are for env={params.environment!r}. To promote, run "
            f"`practice promote-params --from {params.environment} --to {intent_env} "
            f"--template {params.template_id}` which will diff + require confirmation."
        )

    # Layer 3: connect-string heuristic — scan every parameter value for
    # markers of OTHER environments. If env='dev' but a value contains 'prod'
    # in a position that looks like an env-name (e.g. 'foo_prod_high'), warn.
    _CONTRADICTORY_TOKENS = {
        "dev":   ["prod", "production", "uat", "stage", "staging"],
        "test":  ["prod", "production", "uat"],
        "stage": ["prod", "production"],
        "uat":   ["prod", "production"],
        "prod":  ["dev", "uat", "stage", "test", "sandbox"],
    }
    suspect_tokens = _CONTRADICTORY_TOKENS.get(intent_env, [])
    contradictions = []
    for k, v in params.parameters.items():
        if not isinstance(v, str):
            continue
        v_lower = v.lower()
        for tok in suspect_tokens:
            # Two-pattern check:
            #  (a) Word-boundary: tok appears between [_/.@-] or at start/end
            #  (b) Suffix-of-segment: in service-name conventions like
            #      'tenant_alphaprod_high' the env name is glued to the tenant name —
            #      check for tok as a suffix of any underscore-separated segment
            patterns = [
                rf"(?:^|[_/.@-]){tok}(?:[_/.@-]|$)",      # plain word-boundary
                rf"[a-z]+{tok}(?:[_/.@:-]|$)",            # suffix-of-segment (tenant_alphaprod_)
                # tok as prefix of an ATP/ADW/OLTP service-name segment
                # (catches prodatp, devadw, etc.). Whitelist of Oracle suffixes
                # avoids false positives on words like 'devops'.
                rf"^{tok}(?:atp|adw|oltp|otp)\b",
            ]
            if any(re.search(p, v_lower) for p in patterns):
                contradictions.append(f"{k}={v!r} contains env-marker {tok!r}")
                break
    if contradictions:
        raise EnvironmentParamError(
            f"REFUSING APPLY: env={intent_env!r} but parameter values contain "
            f"markers from other environments — possible cross-env leak: {contradictions}. "
            f"Verify the params file matches the intended target."
        )
