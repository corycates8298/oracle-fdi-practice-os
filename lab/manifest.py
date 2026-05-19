"""manifest.py — Template manifest + parameter schema definitions.

A template is identified by:
  - id (e.g., 'practice-epic-cost-center')
  - version (semver)
  - manifest.yaml — declares artifacts, dependencies, FDI compat, validation rules
  - parameters.schema.yaml — declares what deploy-time inputs must be provided

This module parses + validates both files.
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


class ManifestValidationError(Exception):
    """Raised when manifest.yaml or parameters.schema.yaml is malformed."""


# ── Manifest ──────────────────────────────────────────────────────

@dataclass
class FdiCompatibility:
    min: str
    max: str


@dataclass
class Validation:
    """One validation step that runs after deploy."""
    kind: str           # row-count / snapshot-compare / smoke-test
    file: str | None = None
    snapshot: str | None = None
    workbook: str | None = None
    expected_min: int | None = None
    tolerance: float | None = None
    must_render: bool | None = None


@dataclass
class Artifact:
    """One file inside a template that gets applied at deploy time."""
    kind: str           # physical-ddl / grants / semantic-extension / augmentation / workbook
    file: str
    requires: list[str] = field(default_factory=list)


@dataclass
class Manifest:
    id: str
    name: str
    version: str
    authored_by: str
    authored_at: str
    description: str
    fdi_compatibility: FdiCompatibility
    depends_on: list[dict] = field(default_factory=list)
    validated_on: list[dict] = field(default_factory=list)
    parameters: list[str] = field(default_factory=list)
    artifacts: list[Artifact] = field(default_factory=list)
    validation: list[Validation] = field(default_factory=list)
    source_path: Path | None = None
    raw: dict = field(default_factory=dict)
    """The raw yaml-loaded dict, preserved so callers can access fields not
    yet promoted to typed attributes (provenance, readiness, lint_warnings)."""

    def required_parameters(self) -> set[str]:
        return set(self.parameters)

    def artifact_files(self) -> list[str]:
        return [a.file for a in self.artifacts]


# ── ParameterSchema ──────────────────────────────────────────────

@dataclass
class Parameter:
    name: str
    type: str = "string"            # string / int / bool / list
    description: str = ""
    required: bool = True
    default: Any = None
    example: Any = None
    pattern: str | None = None      # regex for string type
    max_length: int | None = None
    validation_kind: str | None = None    # e.g. 'db-object-must-exist'
    validation_object_type: str | None = None  # e.g. 'VIEW'
    min_row_count: int | None = None


@dataclass
class ParameterSchema:
    parameters: list[Parameter] = field(default_factory=list)
    source_path: Path | None = None

    def get(self, name: str) -> Parameter | None:
        for p in self.parameters:
            if p.name == name:
                return p
        return None

    def required_names(self) -> set[str]:
        return {p.name for p in self.parameters if p.required}


# ── Loaders ───────────────────────────────────────────────────────

def load_manifest(path: str | Path) -> Manifest:
    if yaml is None:
        raise ManifestValidationError("PyYAML not installed. pip install pyyaml")
    p = Path(path).expanduser().resolve()
    if not p.exists():
        raise ManifestValidationError(f"Manifest not found: {p}")
    with open(p) as f:
        data = yaml.safe_load(f) or {}

    tpl = data.get("template", data)
    required_top = ["id", "name", "version", "authored_by", "authored_at", "description"]
    for k in required_top:
        if not tpl.get(k):
            raise ManifestValidationError(f"manifest missing required field 'template.{k}'")

    fdi_compat = tpl.get("fdi_compatibility", data.get("fdi_compatibility", {}))
    if not fdi_compat.get("min") or not fdi_compat.get("max"):
        raise ManifestValidationError("fdi_compatibility.min and .max are required")

    artifacts_raw = tpl.get("artifacts", data.get("artifacts", []))
    artifacts = [
        Artifact(kind=a["kind"], file=a["file"], requires=a.get("requires", []) or [])
        for a in artifacts_raw
    ]
    validation_raw = tpl.get("validation", data.get("validation", [])) or []
    validations = [Validation(**v) for v in validation_raw]

    return Manifest(
        id=tpl["id"],
        name=tpl["name"],
        version=tpl["version"],
        authored_by=tpl["authored_by"],
        authored_at=str(tpl["authored_at"]),
        description=tpl["description"].strip(),
        fdi_compatibility=FdiCompatibility(min=fdi_compat["min"], max=fdi_compat["max"]),
        depends_on=tpl.get("depends_on", data.get("depends_on", [])) or [],
        validated_on=tpl.get("validated_on", data.get("validated_on", [])) or [],
        parameters=tpl.get("parameters", data.get("parameters", [])) or [],
        artifacts=artifacts,
        validation=validations,
        source_path=p,
        raw=data,
    )


def load_parameter_schema(path: str | Path) -> ParameterSchema:
    if yaml is None:
        raise ManifestValidationError("PyYAML not installed.")
    p = Path(path).expanduser().resolve()
    if not p.exists():
        raise ManifestValidationError(f"Parameter schema not found: {p}")
    with open(p) as f:
        data = yaml.safe_load(f) or {}

    params_raw = data.get("parameters", {})
    if not isinstance(params_raw, dict):
        raise ManifestValidationError("parameters: must be a mapping of name → spec")

    params = []
    for name, spec in params_raw.items():
        if not isinstance(spec, dict):
            spec = {}
        validation = spec.get("validation", {}) or {}
        params.append(Parameter(
            name=name,
            type=spec.get("type", "string"),
            description=spec.get("description", ""),
            required=spec.get("required", True),
            default=spec.get("default"),
            example=spec.get("example"),
            pattern=(validation or {}).get("pattern") if isinstance(validation, dict) else None,
            max_length=(validation or {}).get("max_length") if isinstance(validation, dict) else None,
            validation_kind=(validation or {}).get("kind") if isinstance(validation, dict) else None,
            validation_object_type=(validation or {}).get("object_type") if isinstance(validation, dict) else None,
            min_row_count=(validation or {}).get("min_row_count") if isinstance(validation, dict) else None,
        ))
    return ParameterSchema(parameters=params, source_path=p)


# ── Convenience: validate manifest references parameter schema ────

def cross_validate(manifest: Manifest, schema: ParameterSchema) -> list[str]:
    """Return list of validation errors (empty list = clean).
    Checks:
      - every parameter named in manifest.parameters is defined in the schema
      - all artifact `kind` values are allowed
      - artifact `requires:` graph has NO CYCLES and references no undefined files
    """
    errors = []
    declared = {p.name for p in schema.parameters}
    for p_name in manifest.parameters:
        if p_name not in declared:
            errors.append(f"manifest references parameter '{p_name}' not defined in parameters.schema.yaml")
    # Verify artifact files have allowed kinds
    allowed_kinds = {"physical-ddl", "physical-ddl-alter", "grants",
                     "semantic-extension", "augmentation", "workbook"}
    for a in manifest.artifacts:
        if a.kind not in allowed_kinds:
            errors.append(f"artifact '{a.file}' has unknown kind '{a.kind}' (allowed: {sorted(allowed_kinds)})")

    # Topological-sort the artifact dependency graph and detect cycles.
    deps_errors = _validate_artifact_dependency_graph(manifest)
    errors.extend(deps_errors)
    return errors


def _validate_artifact_dependency_graph(manifest: Manifest) -> list[str]:
    """Topo-sort artifact `requires:` graph; report cycles and dangling refs.

    Algorithm: Kahn's algorithm (BFS-based topological sort).
    Time: O(V+E). Returns errors for:
      - undefined dependency (artifact references a file not in manifest)
      - cycle (Kahn's leaves nodes unconsumed → cycle in remaining set)
    """
    files = {a.file for a in manifest.artifacts}
    errors = []

    # Build adjacency: dep_file → [depending_files]
    adjacency: dict[str, list[str]] = {f: [] for f in files}
    in_degree: dict[str, int] = {f: 0 for f in files}
    for a in manifest.artifacts:
        for dep in (getattr(a, "requires", None) or []):
            if dep not in files:
                errors.append(f"artifact '{a.file}' requires '{dep}' but that file is not in the manifest")
                continue
            adjacency[dep].append(a.file)
            in_degree[a.file] += 1

    # Kahn's: nodes with in-degree 0 are ready to emit
    ready = [f for f, d in in_degree.items() if d == 0]
    emitted = []
    while ready:
        cur = ready.pop(0)
        emitted.append(cur)
        for depender in adjacency.get(cur, []):
            in_degree[depender] -= 1
            if in_degree[depender] == 0:
                ready.append(depender)

    if len(emitted) < len(files):
        unresolved = [f for f, d in in_degree.items() if d > 0]
        errors.append(
            f"cycle detected in artifact dependency graph — unresolvable files: {unresolved}"
        )
    return errors


def topological_order(manifest: Manifest) -> list[str]:
    """Return artifact files in topological order (deps before depender).
    Raises ManifestValidationError on cycle."""
    errs = _validate_artifact_dependency_graph(manifest)
    if errs:
        raise ManifestValidationError(f"manifest dependency graph invalid: {errs}")
    files = {a.file for a in manifest.artifacts}
    adjacency: dict[str, list[str]] = {f: [] for f in files}
    in_degree: dict[str, int] = {f: 0 for f in files}
    for a in manifest.artifacts:
        for dep in (getattr(a, "requires", None) or []):
            adjacency[dep].append(a.file)
            in_degree[a.file] += 1
    ready = sorted([f for f, d in in_degree.items() if d == 0])
    emitted = []
    while ready:
        cur = ready.pop(0)
        emitted.append(cur)
        for depender in sorted(adjacency.get(cur, [])):
            in_degree[depender] -= 1
            if in_degree[depender] == 0:
                ready.append(depender)
                ready.sort()
    return emitted
