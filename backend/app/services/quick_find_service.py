"""Quick find: look up records by title, name or id prefix, for the command palette.

Live and narrow by design: it matches the stored title/name (case-insensitive
substring) or the start of the record id, straight from the tables, so there is no
index to rebuild and nothing becomes stale. It is not full-text search; the
copilot's BM25 retrieval covers bodies and notes.

Authorization is the same as opening the result: a type is searched only when the
caller's role holds the permission of the page the result links to, and every
candidate row then passes the record-level check that page applies (investigation
membership, evidence restrictions, scenario visibility through its investigation).
Rows that fail are dropped silently, never counted, so a result list cannot reveal
that a hidden record exists.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable, Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, Permission, has_permission
from app.models.asset import Asset
from app.models.assessment import Assessment
from app.models.data_source import DataSource
from app.models.event import Event
from app.models.evidence import Evidence
from app.models.investigation import Investigation
from app.models.media_asset import MediaAsset
from app.models.model_record import ModelRecord
from app.models.scenario import Scenario
from app.models.sensor import Sensor
from app.services import evidence_registry_service, investigation_service, mlops_registry_service

MAX_QUERY_CHARS = 100
PER_TYPE = 5
CANDIDATES_PER_TYPE = 40  # rows fetched before record-level checks drop any
_ID_PREFIX = re.compile(r"^[0-9a-f-]{6,36}$")


@dataclass(frozen=True)
class _Type:
    key: str
    label: str
    model: Any
    column: str
    permission: Permission
    route: Callable[[Any], str]
    org_scoped: bool = True
    detail: Optional[Callable[[Any], Optional[str]]] = None


def _scenario_visible(db: Session, user: AuthenticatedUser, row: Scenario) -> bool:
    if not row.investigation_id:
        return True
    inv = db.get(Investigation, row.investigation_id)
    return inv is not None and inv.organization_id == user.organization_id and investigation_service.user_can_access(db, user, inv)


_RECORD_CHECKS: dict[str, Callable[[Session, AuthenticatedUser, Any], bool]] = {
    "investigation": lambda db, user, row: investigation_service.user_can_access(db, user, row),
    "evidence": lambda db, user, row: evidence_registry_service.evidence_visible(user, row),
    "scenario": _scenario_visible,
}

TYPES: tuple[_Type, ...] = (
    _Type("investigation", "Investigation", Investigation, "title", Permission.INVESTIGATION_READ,
          lambda r: f"/investigations/{r.id}", detail=lambda r: r.status),
    _Type("event", "Event", Event, "title", Permission.EVENT_READ, lambda r: f"/events/{r.id}",
          detail=lambda r: r.event_type),
    _Type("assessment", "Assessment", Assessment, "title", Permission.ASSESSMENT_READ,
          lambda r: f"/fusion/assessments/{r.id}"),
    _Type("evidence", "Evidence", Evidence, "title", Permission.EVIDENCE_READ, lambda r: "/fusion/evidence"),
    _Type("sensor", "Sensor", Sensor, "name", Permission.SENSOR_READ, lambda r: f"/sensors/{r.id}",
          detail=lambda r: r.sensor_type),
    _Type("data_source", "Data source", DataSource, "name", Permission.SOURCE_READ, lambda r: "/sources"),
    _Type("asset", "Asset", Asset, "name", Permission.ASSET_READ, lambda r: "/assets"),
    _Type("media_asset", "Media", MediaAsset, "declared_filename", Permission.MEDIA_READ, lambda r: "/cv/media",
          detail=lambda r: r.media_type),
    _Type("scenario", "Scenario (simulated)", Scenario, "title", Permission.SCENARIO_READ,
          lambda r: f"/scenarios/{r.id}"),
    _Type("model", "Model", ModelRecord, "name", Permission.MLOPS_READ, lambda r: f"/mlops/models/{r.id}",
          org_scoped=False),
)


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def find(db: Session, user: AuthenticatedUser, query: str) -> list[dict]:
    """Up to PER_TYPE readable matches per record type, best first within each type."""
    q = " ".join(query.split())[:MAX_QUERY_CHARS]
    if len(q) < 2:
        return []
    needle = f"%{_escape_like(q.lower())}%"
    id_prefix = q.lower() if _ID_PREFIX.match(q.lower()) else None
    results: list[dict] = []
    for t in TYPES:
        if not has_permission(user.role, t.permission):
            continue
        col = getattr(t.model, t.column)
        match = func.lower(col).like(needle, escape="\\")
        if id_prefix:
            match = or_(match, t.model.id.like(f"{_escape_like(id_prefix)}%", escape="\\"))
        scope = (t.model.organization_id == user.organization_id) if t.org_scoped \
            else mlops_registry_service.visible_clause(user.organization_id)
        # Prefix matches first, then the most recently changed.
        starts = func.lower(col).like(f"{_escape_like(q.lower())}%", escape="\\")
        stmt = (select(t.model).where(scope, match)
                .order_by(starts.desc(), t.model.updated_at.desc()).limit(CANDIDATES_PER_TYPE))
        check = _RECORD_CHECKS.get(t.key)
        kept = 0
        for row in db.scalars(stmt):
            if check is not None and not check(db, user, row):
                continue
            results.append({
                "type": t.key, "type_label": t.label, "id": row.id, "title": getattr(row, t.column),
                "detail": t.detail(row) if t.detail else None, "url": t.route(row),
                "simulated": t.key == "scenario",
            })
            kept += 1
            if kept >= PER_TYPE:
                break
    return results
