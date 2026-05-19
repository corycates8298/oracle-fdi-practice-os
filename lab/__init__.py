"""FDI/OAC Practice OS — Lab framework.

Templating layer for the unified Practice OS: parameterized engagement
artifacts (DDL, grants, semantic extensions, augmentations, workbooks, tests)
re-deployable to any new Alithya FDI tenant in minutes.

Modules:
    manifest          — Template manifest + parameter-schema validation
    parameterizer     — {{ placeholder }} substitution engine
    snapshotter       — Pre-deploy state capture for rollback
    importer          — Orchestrate apply (DDL → grants → semantic → aug → workbook)
    exporter          — Reverse: working tenant → parameterized template
    validator         — Run tests/ assertions after deploy
    readiness         — SIM_ONLY / TENANT_READ_VALIDATED / ... label enforcement
    catalog           — Promotion state machine (DRAFT→DEV→TEST→RELEASED)
    cli               — `practice` CLI entry point

All modules are pure Python (no Oracle dependency for the framework itself).
Oracle execution happens via SQLcl subprocess + REST calls. The framework can
be exercised against the local FDI Simulator (DuckDB) or against the FDI
Simulator MCP tools for skill-dev work without touching a real Oracle tenant.
"""

from .manifest import (
    Manifest,
    ParameterSchema,
    Parameter,
    ManifestValidationError,
    load_manifest,
    load_parameter_schema,
)
from .parameterizer import (
    Parameterizer,
    ParameterizationError,
    materialize_template,
)
from .readiness import (
    ReadinessLabel,
    READINESS_ORDER,
    is_client_ready,
)
from .catalog import (
    Catalog,
    PromotionState,
    PromotionError,
)

__all__ = [
    "Manifest",
    "ParameterSchema",
    "Parameter",
    "ManifestValidationError",
    "load_manifest",
    "load_parameter_schema",
    "Parameterizer",
    "ParameterizationError",
    "materialize_template",
    "ReadinessLabel",
    "READINESS_ORDER",
    "is_client_ready",
    "Catalog",
    "PromotionState",
    "PromotionError",
]

__version__ = "0.1.0"
