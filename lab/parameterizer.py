"""parameterizer.py — Substitution engine for {{ parameter_name }} placeholders.

Reads:
  manifest.yaml — list of artifacts
  parameters.schema.yaml — what inputs are allowed/required
  clients/<slug>/parameters/<template-id>.params.yaml — actual values

Outputs:
  clients/<slug>/deploys/<deploy-id>/staged/ — materialized artifacts

Validation BEFORE any substitution:
  - Required params present
  - Pattern matches
  - max_length respected
  - No leftover {{ ... }} placeholders in materialized output

Validation AFTER substitution:
  - Every artifact file produces output (sanity)
  - DB-object-must-exist checks deferred to the importer (it has DB conn)
"""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:
    yaml = None

from .manifest import Manifest, ParameterSchema, Parameter, ManifestValidationError


class ParameterizationError(Exception):
    """Raised when parameter substitution fails (missing param, invalid value, etc.)."""


PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}")


# Oracle reserved words that must NOT be used as identifiers, even if they
# pass an uppercase-alpha-only pattern. Anything here triggers validation rejection
# for any parameter of `kind: oracle-identifier`.
# Source: Oracle Database 23ai Reference - "Oracle Reserved Words" section.
ORACLE_RESERVED_WORDS = frozenset({
    "ACCESS", "ADD", "ALL", "ALTER", "AND", "ANY", "AS", "ASC", "AUDIT",
    "BETWEEN", "BY", "CHAR", "CHECK", "CLUSTER", "COLUMN", "COMMENT",
    "COMPRESS", "CONNECT", "CREATE", "CURRENT", "DATE", "DECIMAL", "DEFAULT",
    "DELETE", "DESC", "DISTINCT", "DROP", "ELSE", "EXCLUSIVE", "EXISTS",
    "FILE", "FLOAT", "FOR", "FROM", "GRANT", "GROUP", "HAVING", "IDENTIFIED",
    "IMMEDIATE", "IN", "INCREMENT", "INDEX", "INITIAL", "INSERT", "INTEGER",
    "INTERSECT", "INTO", "IS", "LEVEL", "LIKE", "LOCK", "LONG", "MAXEXTENTS",
    "MINUS", "MLSLABEL", "MODE", "MODIFY", "NOAUDIT", "NOCOMPRESS", "NOT",
    "NOWAIT", "NULL", "NUMBER", "OF", "OFFLINE", "ON", "ONLINE", "OPTION",
    "OR", "ORDER", "PCTFREE", "PRIOR", "PUBLIC", "RAW", "RENAME", "RESOURCE",
    "REVOKE", "ROW", "ROWID", "ROWNUM", "ROWS", "SELECT", "SESSION", "SET",
    "SHARE", "SIZE", "SMALLINT", "START", "SUCCESSFUL", "SYNONYM", "SYSDATE",
    "TABLE", "THEN", "TO", "TRIGGER", "UID", "UNION", "UNIQUE", "UPDATE",
    "USER", "VALIDATE", "VALUES", "VARCHAR", "VARCHAR2", "VIEW", "WHENEVER",
    "WHERE", "WITH",
})


def is_safe_oracle_identifier(value: str) -> tuple[bool, str]:
    """Return (is_safe, reason). Validates an unquoted Oracle identifier:
      - Pattern ^[A-Z][A-Z0-9_$#]{0,29}$
      - Not in ORACLE_RESERVED_WORDS
      - No SQL-injection metacharacters even if regex passes
    Used by validate_inputs() for parameters whose schema marks them as
    `kind: oracle-identifier` (schema_owner, role names, table names).
    """
    if not isinstance(value, str):
        return (False, f"not a string ({type(value).__name__})")
    if not re.match(r"^[A-Z][A-Z0-9_$#]{0,29}$", value):
        return (False, "must match ^[A-Z][A-Z0-9_$#]{0,29}$")
    if value.upper() in ORACLE_RESERVED_WORDS:
        return (False, f"'{value}' is an Oracle reserved word")
    return (True, "")


@dataclass
class Parameterizer:
    manifest: Manifest
    schema: ParameterSchema

    def validate_inputs(self, inputs: dict) -> list[str]:
        """Pure validation: required params + type/pattern/length. No DB."""
        errors = []
        required = self.schema.required_names()
        for name in required:
            if name not in inputs:
                # Allow if the param has a default
                p = self.schema.get(name)
                if p is None or p.default is None:
                    errors.append(f"missing required parameter '{name}'")

        for name, value in inputs.items():
            p = self.schema.get(name)
            if p is None:
                errors.append(f"parameter '{name}' is not declared in parameters.schema.yaml")
                continue
            # Type
            if p.type == "string" and not isinstance(value, str):
                errors.append(f"parameter '{name}' expected string, got {type(value).__name__}")
            elif p.type == "int" and not isinstance(value, int):
                errors.append(f"parameter '{name}' expected int, got {type(value).__name__}")
            elif p.type == "bool" and not isinstance(value, bool):
                errors.append(f"parameter '{name}' expected bool, got {type(value).__name__}")
            # Pattern
            if p.pattern and isinstance(value, str):
                if not re.match(p.pattern, value):
                    errors.append(f"parameter '{name}' value '{value}' does not match pattern {p.pattern!r}")
            # max_length
            if p.max_length and isinstance(value, str) and len(value) > p.max_length:
                errors.append(f"parameter '{name}' length {len(value)} > max_length {p.max_length}")
            # Oracle reserved-word check on any identifier-typed parameter.
            # We treat schema_owner + any *_role_name + any *_table_name as identifiers
            # by default. Schema can opt out via param.allow_reserved_word = True.
            if isinstance(value, str) and not getattr(p, "allow_reserved_word", False):
                if (name == "schema_owner" or "_role_name" in name or
                        "_table_name" in name or "_schema" in name):
                    safe, reason = is_safe_oracle_identifier(value)
                    if not safe:
                        errors.append(f"parameter '{name}' value {value!r} fails identifier safety: {reason}")
        return errors

    def merged_inputs(self, inputs: dict) -> dict:
        """Apply defaults for missing parameters."""
        merged = dict(inputs)
        for p in self.schema.parameters:
            if p.name not in merged and p.default is not None:
                merged[p.name] = p.default
        return merged

    def substitute(self, text: str, inputs: dict) -> tuple[str, list[str]]:
        """Replace {{ name }} occurrences with values from inputs.
        Returns (output_text, list_of_unresolved_placeholders)."""
        unresolved = []

        def _sub(match: re.Match) -> str:
            name = match.group(1)
            if name not in inputs:
                unresolved.append(name)
                return match.group(0)   # leave placeholder for later detection
            value = inputs[name]
            return str(value)

        out = PLACEHOLDER_RE.sub(_sub, text)
        return out, unresolved


def materialize_template(
    manifest: Manifest,
    schema: ParameterSchema,
    inputs: dict,
    template_dir: Path | str,
    staged_dir: Path | str,
) -> dict[str, Path]:
    """Apply parameter substitution to every artifact in the template.
    Returns {artifact_file: materialized_path}.

    Raises ParameterizationError on any validation failure or unresolved placeholder."""
    template_dir = Path(template_dir).expanduser().resolve()
    staged_dir = Path(staged_dir).expanduser().resolve()

    if not template_dir.exists():
        raise ParameterizationError(f"template directory not found: {template_dir}")

    pz = Parameterizer(manifest=manifest, schema=schema)
    errors = pz.validate_inputs(inputs)
    if errors:
        raise ParameterizationError("Input validation failed:\n  - " + "\n  - ".join(errors))

    merged = pz.merged_inputs(inputs)

    staged_dir.mkdir(parents=True, exist_ok=True)

    materialized: dict[str, Path] = {}
    all_unresolved = {}

    for artifact in manifest.artifacts:
        src = template_dir / artifact.file
        if not src.exists():
            raise ParameterizationError(f"artifact source missing: {src}")
        dst = staged_dir / artifact.file
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            text = src.read_text()
            out, unresolved = pz.substitute(text, merged)
            if unresolved:
                all_unresolved[artifact.file] = unresolved
            dst.write_text(out)
            materialized[artifact.file] = dst
        except UnicodeDecodeError:
            # Binary file — copy raw (no substitution)
            shutil.copy(src, dst)
            materialized[artifact.file] = dst

    if all_unresolved:
        msg_lines = []
        for f, names in all_unresolved.items():
            msg_lines.append(f"  {f}: unresolved {names}")
        raise ParameterizationError(
            "Unresolved placeholders after substitution:\n" + "\n".join(msg_lines))

    return materialized
