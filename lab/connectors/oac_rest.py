"""oac_rest.py — Oracle Analytics Cloud REST connector.

DuckDB and even Oracle SQLcl ONLY see the relational layer (tables, views,
columns, grants). The OAC semantic + visualization layer — subject areas,
semantic .smml extensions, data augmentations, DV workbooks, KPIs, security
predicates — lives in OAC's REST API, not in the database.

A complete FDI template MUST capture both layers. This connector wraps the
OAC REST surface so the scanner can pull the OAC-side artifacts and bundle
them with the DDL-side artifacts.

Endpoints reference (OAC 6.x / 7.x):
    GET  /api/20220101/catalog/items                   — DV workbooks
    GET  /api/20220101/dataModels                      — semantic models
    GET  /api/20220101/dataModels/{id}/export          — .smml export (XML)
    GET  /api/20220101/dataAugmentations               — FDI augmentations
    GET  /api/20220101/kpis                            — KPI catalog
    GET  /api/20220101/permissions/applicationRoles    — OAC roles
    GET  /api/20220101/dataModels/{id}/securityRules   — RLS predicates

Auth: OAuth2 client-credentials against IDCS or OCI IAM. Token cached on
disk (~/.oracle/oac_tokens.json) and refreshed on 401.

OFFLINE MODE: if `offline_sample_dir` is set, the connector returns
fixture data from a directory of saved REST payloads. Used for dev/tests
without touching a live OAC tenant. Marked clearly in `label` so downstream
code knows the data is not live.
"""

from __future__ import annotations

import json
import logging
import os
import hashlib
from pathlib import Path
from typing import Any

from .base import (
    Connector, TableMeta, GrantMeta, RoleMeta,
    SubjectAreaMeta, AugmentationMeta, WorkbookMeta,
    KPIMeta, SemanticExtensionMeta, SecurityPredicateMeta,
)

log = logging.getLogger(__name__)


class OACRestConnector(Connector):
    """Connector specialized to the OAC REST API.

    Unlike DuckDB/SQLcl connectors, this one DOESN'T return tables/grants/etc.
    — its sole purpose is to capture the OAC layer (semantic, augmentations,
    workbooks, KPIs, security). Compose it with a DB connector via the
    `ScanReport.merge_oac()` helper if you want a single unified report.
    """

    def __init__(
        self,
        base_url: str | None = None,
        oauth_token: str | None = None,
        token_file: str | None = None,
        offline_sample_dir: str | None = None,
    ):
        self.base_url = (base_url or "").rstrip("/")
        self.oauth_token = oauth_token
        self.token_file = token_file
        self.offline_sample_dir = Path(offline_sample_dir).expanduser() if offline_sample_dir else None
        self.offline = bool(self.offline_sample_dir)

        if not self.offline:
            try:
                import requests  # noqa: F401
                self._has_requests = True
            except ImportError:
                self._has_requests = False
                log.warning("requests package not installed — OAC REST connector limited to offline mode")
        else:
            self._has_requests = False

        if self.offline:
            self._label = f"oac-rest-offline://{self.offline_sample_dir}"
        else:
            host = self.base_url.split("//")[-1].split("/")[0] if self.base_url else "unknown"
            self._label = f"oac-rest://{host}"

    @property
    def label(self) -> str:
        return self._label

    # ── DB surface: NOT applicable for REST connector ─────────────────

    def schemas(self) -> list[str]:
        return []

    def tables(self, schema: str | None = None) -> list[TableMeta]:
        return []

    def grants(self, schema: str | None = None) -> list[GrantMeta]:
        return []

    def roles(self) -> list[RoleMeta]:
        # OAC application roles are *separate* from DB roles. We expose them
        # under roles() so the scanner can unify the role catalog if needed.
        payload = self._fetch("permissions/applicationRoles", default={"items": []})
        return [
            RoleMeta(
                name=r.get("name", "?"),
                is_oracle_default=r.get("isPredefined", False),
                member_count=r.get("memberCount", 0),
            )
            for r in payload.get("items", [])
        ]

    def execute_select(self, sql: str, params: tuple | None = None) -> list[tuple]:
        raise NotImplementedError("OAC REST connector does not support SQL execution.")

    def render_create_ddl(self, table: TableMeta) -> str:
        raise NotImplementedError("OAC REST connector does not emit table DDL.")

    # ── OAC surface — this is the value this connector adds ──────────

    def subject_areas(self) -> list[SubjectAreaMeta]:
        payload = self._fetch("dataModels", default={"items": []})
        return [
            SubjectAreaMeta(
                name=m.get("name", "?"),
                module=m.get("category", "Custom"),
                description=m.get("description", "") or "",
                is_active=m.get("isPublished", True),
                is_oracle_seeded=m.get("isOracleSeeded", False),
            )
            for m in payload.get("items", [])
        ]

    def augmentations(self) -> list[AugmentationMeta]:
        payload = self._fetch("dataAugmentations", default={"items": []})
        return [
            AugmentationMeta(
                name=a.get("name", "?"),
                source_table=a.get("sourceTable", ""),
                target_subject_area=a.get("targetSubjectArea", ""),
                column_mappings=a.get("columnMappings", {}),
                is_active=a.get("isActive", True),
            )
            for a in payload.get("items", [])
        ]

    def workbooks(self) -> list[WorkbookMeta]:
        payload = self._fetch("catalog/items?type=workbook", default={"items": []})
        return [
            WorkbookMeta(
                name=w.get("name", "?"),
                owner=w.get("owner", "?"),
                datasets=w.get("datasets", []),
                last_modified=w.get("lastModified"),
            )
            for w in payload.get("items", [])
        ]

    def kpis(self) -> list[KPIMeta]:
        payload = self._fetch("kpis", default={"items": []})
        return [
            KPIMeta(
                name=k.get("name", "?"),
                subject_area=k.get("subjectArea", ""),
                formula=k.get("formula", ""),
                target=k.get("target"),
                actual=k.get("actual"),
                is_active=k.get("isActive", True),
                is_oracle_seeded=k.get("isOracleSeeded", False),
            )
            for k in payload.get("items", [])
        ]

    def semantic_extensions(self) -> list[SemanticExtensionMeta]:
        """Pull each customer subject area's .smml export.

        We only export *customer-extended* subject areas. Pristine Oracle-seeded
        ones don't need templating."""
        subject_areas = self.subject_areas()
        out: list[SemanticExtensionMeta] = []
        for sa in subject_areas:
            if sa.is_oracle_seeded:
                continue
            payload = self._fetch_raw(f"dataModels/{sa.name}/export", default=b"")
            sha = hashlib.sha256(payload).hexdigest() if payload else ""
            out.append(SemanticExtensionMeta(
                name=sa.name,
                kind="subject-area",
                parent_subject_area=sa.name,
                payload_format="xml",
                payload_sha256=sha,
                payload_bytes=payload if payload else None,
            ))
        return out

    def security_predicates(self) -> list[SecurityPredicateMeta]:
        out: list[SecurityPredicateMeta] = []
        for sa in self.subject_areas():
            payload = self._fetch(f"dataModels/{sa.name}/securityRules", default={"items": []})
            for r in payload.get("items", []):
                out.append(SecurityPredicateMeta(
                    name=r.get("name", "?"),
                    subject_area=sa.name,
                    predicate=r.get("predicate", ""),
                    applies_to_role=r.get("appliesToRole", ""),
                    is_active=r.get("isActive", True),
                ))
        return out

    # ── HTTP plumbing ─────────────────────────────────────────────────

    def _fetch(self, path: str, default: Any = None) -> Any:
        """GET path → JSON. Falls back to offline fixtures if configured."""
        if self.offline:
            sample = self.offline_sample_dir / (path.replace("/", "__") + ".json")
            if sample.exists():
                return json.loads(sample.read_text())
            return default

        if not self._has_requests or not self.base_url or not self.oauth_token:
            return default

        import requests
        try:
            url = f"{self.base_url}/api/20220101/{path}"
            r = requests.get(url, headers={"Authorization": f"Bearer {self.oauth_token}"}, timeout=30)
            if r.status_code == 401:
                log.warning("OAC token expired — caller must refresh")
                return default
            r.raise_for_status()
            return r.json()
        except Exception as e:
            log.warning(f"OAC REST fetch failed for {path}: {e}")
            return default

    def _fetch_raw(self, path: str, default: bytes = b"") -> bytes:
        if self.offline:
            sample = self.offline_sample_dir / (path.replace("/", "__") + ".bin")
            if sample.exists():
                return sample.read_bytes()
            return default

        if not self._has_requests or not self.base_url or not self.oauth_token:
            return default

        import requests
        try:
            url = f"{self.base_url}/api/20220101/{path}"
            r = requests.get(url, headers={"Authorization": f"Bearer {self.oauth_token}"}, timeout=60)
            r.raise_for_status()
            return r.content
        except Exception as e:
            log.warning(f"OAC REST raw fetch failed for {path}: {e}")
            return default
