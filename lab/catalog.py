"""catalog.py — Promotion state machine for the template library.

States:
  DRAFT             — initial author state, not yet validated on any tenant
  DEV_VALIDATED     — deploy-then-test passes on at least 1 dev tenant (e.g. dev1atp)
  TEST_VALIDATED    — passes on a fresh tenant where the template hasn't been applied before
  RELEASED          — manual sign-off + production-grade tenant test
  DEPRECATED        — replaced by a newer version OR known incompatibility

State file: clients/_template/catalog.yaml (one entry per template+version)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None


class PromotionState(str, Enum):
    DRAFT = "DRAFT"
    DEV_VALIDATED = "DEV_VALIDATED"
    TEST_VALIDATED = "TEST_VALIDATED"
    RELEASED = "RELEASED"
    DEPRECATED = "DEPRECATED"


class PromotionError(Exception):
    pass


# Allowed transitions
_ALLOWED = {
    PromotionState.DRAFT: {PromotionState.DEV_VALIDATED},
    PromotionState.DEV_VALIDATED: {PromotionState.TEST_VALIDATED, PromotionState.DRAFT},
    PromotionState.TEST_VALIDATED: {PromotionState.RELEASED, PromotionState.DEV_VALIDATED},
    PromotionState.RELEASED: {PromotionState.DEPRECATED, PromotionState.TEST_VALIDATED},
    PromotionState.DEPRECATED: set(),
}


@dataclass
class CatalogEntry:
    template_id: str
    version: str
    state: PromotionState = PromotionState.DRAFT
    promoted_at: str | None = None
    approved_by: str | None = None
    validations: list[dict] = field(default_factory=list)


@dataclass
class Catalog:
    path: Path
    entries: list[CatalogEntry] = field(default_factory=list)

    @classmethod
    def load(cls, path: str | Path) -> "Catalog":
        if yaml is None:
            raise PromotionError("PyYAML not installed.")
        p = Path(path).expanduser().resolve()
        if not p.exists():
            return cls(path=p, entries=[])
        data = yaml.safe_load(p.read_text()) or {}
        entries = []
        for tpl_id, versions in (data.get("templates", {}) or {}).items():
            for v in versions or []:
                entries.append(CatalogEntry(
                    template_id=tpl_id,
                    version=v["version"],
                    state=PromotionState(v.get("state", "DRAFT")),
                    promoted_at=v.get("promoted_at"),
                    approved_by=v.get("approved_by"),
                    validations=v.get("validations", []) or [],
                ))
        return cls(path=p, entries=entries)

    def save(self) -> None:
        if yaml is None:
            raise PromotionError("PyYAML not installed.")
        # group by template_id
        groups: dict[str, list[dict]] = {}
        for e in self.entries:
            groups.setdefault(e.template_id, []).append({
                "version": e.version,
                "state": e.state.value,
                "promoted_at": e.promoted_at,
                "approved_by": e.approved_by,
                "validations": e.validations,
            })
        out = {"templates": [{"id": tid, "versions": vs} for tid, vs in groups.items()]}
        # rewrite as nested mapping for human readability
        out = {"templates": {tid: vs for tid, vs in groups.items()}}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(yaml.safe_dump(out, default_flow_style=False, sort_keys=False))

    def find(self, template_id: str, version: str) -> CatalogEntry | None:
        for e in self.entries:
            if e.template_id == template_id and e.version == version:
                return e
        return None

    def upsert(self, entry: CatalogEntry) -> None:
        for i, e in enumerate(self.entries):
            if e.template_id == entry.template_id and e.version == entry.version:
                self.entries[i] = entry
                return
        self.entries.append(entry)

    def promote(
        self,
        template_id: str,
        version: str,
        target_state: PromotionState,
        approved_by: str | None = None,
        validation_entry: dict | None = None,
    ) -> CatalogEntry:
        entry = self.find(template_id, version)
        if entry is None:
            if target_state != PromotionState.DRAFT:
                raise PromotionError(f"{template_id}:{version} not in catalog; create at DRAFT first")
            entry = CatalogEntry(template_id=template_id, version=version,
                                  state=PromotionState.DRAFT)
            self.upsert(entry)
            self.save()
            return entry

        allowed = _ALLOWED.get(entry.state, set())
        if target_state not in allowed:
            raise PromotionError(
                f"transition {entry.state.value} → {target_state.value} not allowed. "
                f"From {entry.state.value} can go to: {[s.value for s in allowed] or '(none)'}"
            )

        # RELEASED requires approver
        if target_state == PromotionState.RELEASED and not approved_by:
            raise PromotionError("transition to RELEASED requires approved_by")

        entry.state = target_state
        entry.promoted_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if approved_by:
            entry.approved_by = approved_by
        if validation_entry:
            entry.validations.append(validation_entry)
        self.upsert(entry)
        self.save()
        return entry
