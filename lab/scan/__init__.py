"""FDI tenant scanning + customization detection.

scanner.py    — Discovery engine, produces a ScanReport
baseline.py   — Oracle-seeded FDI object pattern recognizer
classifier.py — Claude-powered ambiguity resolution
generator.py  — Auto-generate parameterized template from classified scan
"""

from .scanner import ScanReport, scan_tenant
from .baseline import (
    is_oracle_seeded_object,
    is_oracle_seeded_role,
    is_fdi_oax_role,
    looks_like_test_fixture,
    learn_from_corpus,
    TenantProfile,
    OAX_ROLE_PATTERN,
    ORACLE_SEEDED_TABLE_PREFIXES,
    CUSTOMER_CUSTOM_PREFIXES,
)
from .generator import generate_template_from_scan, generate_x_column_overlay

__all__ = [
    "ScanReport",
    "scan_tenant",
    "is_oracle_seeded_object",
    "is_oracle_seeded_role",
    "is_fdi_oax_role",
    "looks_like_test_fixture",
    "learn_from_corpus",
    "TenantProfile",
    "OAX_ROLE_PATTERN",
    "ORACLE_SEEDED_TABLE_PREFIXES",
    "CUSTOMER_CUSTOM_PREFIXES",
    "generate_template_from_scan",
    "generate_x_column_overlay",
]
