"""Source registry: who or what the reporting comes from, and how that reporting has held up.

A source has a code name (unique in the organization), a kind, a status, a handler and the reliability it is
credited with (A–F, optional). Evidence items are attributed to one source each. The track record is computed
from the attributed evidence's Admiralty grades (``info_credibility`` 1–6):

- corroborated: graded 1 (confirmed) or 2 (probably true); refuted: graded 5 (improbable);
- corroboration rate: corroborated / graded items that could be judged (1–5; 6 "cannot be judged" is left out);
- by month: graded items and their corroboration rate, oldest first, for the trend;
- a flag when the record disagrees with the stated reliability over at least ``MIN_GRADED`` graded items:
  credited A or B but under half corroborated (*below stated*), or credited C–F with 80%+ corroborated
  (*above stated*).

Evidence the reader cannot see is counted, not listed. Reading needs `investigation:read`; changes
`investigation:manage`; every change is audited (`source.*`).
"""
from __future__ import annotations

from collections import defaultdict
from typing import Iterable, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, Role
from app.models.evidence import Evidence
from app.models.sources_review import RELIABILITY, SOURCE_KINDS, SOURCE_STATUSES, IntelSource, SourceAttribution
from app.models.user import User
from app.services import audit_service, evidence_registry_service as registry, evidence_service
from app.services.workspace_errors import conflict, invalid, not_found

MAX_SOURCES = 500
MIN_GRADED = 5


def _audit(db: Session, user: AuthenticatedUser, action: str, sid: str, request_id: Optional[str], **meta) -> None:
    audit_service.record(db, action=f"source.{action}", actor_user_id=user.id, organization_id=user.organization_id,
                         target_type="intel_source", target_id=sid, request_id=request_id, context_metadata=meta)


def _text(value: Optional[str], field: str, limit: int, required: bool = False) -> str:
    v = (value or "").strip()
    if required and not v:
        raise invalid(f"{field} is required.")
    if len(v) > limit:
        raise invalid(f"{field} is longer than {limit} characters.")
    return v


def _get(db: Session, user: AuthenticatedUser, sid: str) -> IntelSource:
    s = db.get(IntelSource, sid)
    if s is None or s.organization_id != user.organization_id:
        raise not_found("Source")
    return s


def _handler(db: Session, user: AuthenticatedUser, uid: Optional[str]) -> Optional[str]:
    if not uid:
        return None
    u = db.get(User, uid)
    if u is None or u.organization_id != user.organization_id or not u.is_active or u.role == Role.VIEWER.value:
        raise invalid("The handler must be an active member of the organization who can manage investigations.")
    return u.id


def _check(kind: Optional[str], status: Optional[str], reliability: Optional[str]) -> None:
    if kind is not None and kind not in SOURCE_KINDS:
        raise invalid(f"Kind must be one of: {', '.join(SOURCE_KINDS)}.")
    if status is not None and status not in SOURCE_STATUSES:
        raise invalid(f"Status must be one of: {', '.join(SOURCE_STATUSES)}.")
    if reliability is not None and reliability not in RELIABILITY:
        raise invalid("Stated reliability is a letter from A to F.")


def track_record(stated: Optional[str], evidence: Iterable[Evidence]) -> dict:
    graded = [e for e in evidence if e.info_credibility]
    judged = [e for e in graded if e.info_credibility != "6"]
    corroborated = sum(1 for e in judged if e.info_credibility in ("1", "2"))
    refuted = sum(1 for e in judged if e.info_credibility == "5")
    rate = round(100 * corroborated / len(judged)) if judged else None
    months: dict[str, list[Evidence]] = defaultdict(list)
    for e in judged:
        when = e.graded_at or e.created_at
        months[when.strftime("%Y-%m")].append(e)
    trend = [{"month": m, "graded": len(items), "corroborated": sum(1 for e in items if e.info_credibility in ("1", "2")),
              "rate": round(100 * sum(1 for e in items if e.info_credibility in ("1", "2")) / len(items))}
             for m, items in sorted(months.items())]
    credibility = {c: sum(1 for e in graded if e.info_credibility == c) for c in ("1", "2", "3", "4", "5", "6")}
    flag = None
    if stated and len(judged) >= MIN_GRADED and rate is not None:
        if stated in ("A", "B") and rate < 50:
            flag = "below_stated"
        elif stated in ("C", "D", "E", "F") and rate >= 80:
            flag = "above_stated"
    return {"graded": len(graded), "judged": len(judged), "corroborated": corroborated, "refuted": refuted,
            "corroboration_rate": rate, "credibility": credibility, "trend": trend, "flag": flag, "min_graded": MIN_GRADED}


def _bundle(db: Session, user: AuthenticatedUser, sources: list[IntelSource], with_items: bool) -> list[dict]:
    ids = [s.id for s in sources]
    atts = list(db.scalars(select(SourceAttribution).where(SourceAttribution.source_id.in_(ids)))) if ids else []
    ev = {e.id: e for e in db.scalars(select(Evidence).where(Evidence.id.in_({a.evidence_id for a in atts})))} if atts else {}
    handlers = {s.handler_user_id for s in sources if s.handler_user_id}
    names = {u.id: (u.display_name or u.username) for u in db.scalars(select(User).where(User.id.in_(handlers)))} if handlers else {}
    by_src: dict[str, list[Evidence]] = defaultdict(list)
    for a in atts:
        if a.evidence_id in ev:
            by_src[a.source_id].append(ev[a.evidence_id])
    out = []
    for s in sources:
        items = by_src.get(s.id, [])
        visible = [e for e in items if registry.evidence_visible(user, e)]
        row = {"id": s.id, "codename": s.codename, "kind": s.kind, "description": s.description, "status": s.status,
               "stated_reliability": s.stated_reliability, "handler_user_id": s.handler_user_id,
               "handler_name": names.get(s.handler_user_id or ""), "evidence_count": len(items), "hidden_evidence": len(items) - len(visible),
               "record": track_record(s.stated_reliability, items), "created_at": s.created_at, "updated_at": s.updated_at}
        if with_items:
            visible.sort(key=lambda e: e.graded_at or e.created_at, reverse=True)
            row["evidence"] = [{"id": e.id, "title": e.title, "evidence_type": e.evidence_type,
                                "grade": f"{e.source_reliability or '?'}{e.info_credibility or '?'}" if (e.source_reliability or e.info_credibility) else None,
                                "graded_at": e.graded_at, "created_at": e.created_at} for e in visible[:200]]
        out.append(row)
    return out


def list_sources(db: Session, user: AuthenticatedUser) -> list[dict]:
    sources = list(db.scalars(select(IntelSource).where(IntelSource.organization_id == user.organization_id)))
    order = {s: i for i, s in enumerate(SOURCE_STATUSES)}
    sources.sort(key=lambda s: (order.get(s.status, 9), s.codename.lower()))
    return _bundle(db, user, sources, with_items=False)


def one(db: Session, user: AuthenticatedUser, sid: str) -> dict:
    return _bundle(db, user, [_get(db, user, sid)], with_items=True)[0]


def create(db: Session, user: AuthenticatedUser, *, codename: str, kind: str, description: str, stated_reliability: Optional[str],
           handler_user_id: Optional[str], request_id: Optional[str]) -> IntelSource:
    org = user.organization_id
    if _count(db, org) >= MAX_SOURCES:
        raise conflict(f"At most {MAX_SOURCES} sources per organization.")
    name = _text(codename, "Code name", 60, True)
    if db.scalar(select(IntelSource.id).where(IntelSource.organization_id == org, func.lower(IntelSource.codename) == name.lower())):
        raise conflict(f"{name} is already in the registry.")
    _check(kind, None, stated_reliability)
    s = IntelSource(organization_id=org, codename=name, kind=kind, description=_text(description, "Description", 2000), status="active",
                    stated_reliability=stated_reliability, handler_user_id=_handler(db, user, handler_user_id), created_by_user_id=user.id)
    db.add(s)
    db.flush()
    _audit(db, user, "create", s.id, request_id, codename=name, kind=kind)
    return s


def _count(db: Session, org: str) -> int:
    return int(db.scalar(select(func.count()).select_from(IntelSource).where(IntelSource.organization_id == org)) or 0)


def update(db: Session, user: AuthenticatedUser, sid: str, fields: dict, request_id: Optional[str]) -> IntelSource:
    s = _get(db, user, sid)
    before = {"status": s.status, "stated_reliability": s.stated_reliability}
    _check(fields.get("kind"), fields.get("status"), fields.get("stated_reliability"))
    if fields.get("codename") is not None:
        name = _text(fields["codename"], "Code name", 60, True)
        clash = db.scalar(select(IntelSource.id).where(IntelSource.organization_id == s.organization_id,
                                                       func.lower(IntelSource.codename) == name.lower(), IntelSource.id != s.id))
        if clash:
            raise conflict(f"{name} is already in the registry.")
        s.codename = name
    for key in ("kind", "status"):
        if fields.get(key) is not None:
            setattr(s, key, fields[key])
    if "stated_reliability" in fields:
        s.stated_reliability = fields["stated_reliability"]
    if fields.get("description") is not None:
        s.description = _text(fields["description"], "Description", 2000)
    if "handler_user_id" in fields:
        s.handler_user_id = _handler(db, user, fields["handler_user_id"])
    _audit(db, user, "update", s.id, request_id, fields=sorted(fields), before=before,
           after={"status": s.status, "stated_reliability": s.stated_reliability})
    db.flush()
    return s


def delete(db: Session, user: AuthenticatedUser, sid: str, request_id: Optional[str]) -> None:
    s = _get(db, user, sid)
    n = int(db.scalar(select(func.count()).select_from(SourceAttribution).where(SourceAttribution.source_id == s.id)) or 0)
    if n:
        raise conflict(f"{s.codename} has {n} attributed evidence item(s); retire it instead of deleting it.")
    _audit(db, user, "delete", s.id, request_id, codename=s.codename)
    db.delete(s)
    db.flush()


def _evidence(db: Session, user: AuthenticatedUser, evidence_id: str) -> Evidence:
    ev = evidence_service.get_evidence(db, user.organization_id, evidence_id)
    if ev is None or not registry.evidence_visible(user, ev):
        raise not_found("Evidence")
    return ev


def source_of(db: Session, user: AuthenticatedUser, evidence_id: str) -> Optional[dict]:
    ev = _evidence(db, user, evidence_id)
    a = db.scalar(select(SourceAttribution).where(SourceAttribution.evidence_id == ev.id))
    if a is None:
        return None
    s = db.get(IntelSource, a.source_id)
    return {"id": s.id, "codename": s.codename, "kind": s.kind, "status": s.status, "stated_reliability": s.stated_reliability} if s else None


def attribute(db: Session, user: AuthenticatedUser, evidence_id: str, source_id: Optional[str], request_id: Optional[str]) -> Optional[dict]:
    ev = _evidence(db, user, evidence_id)
    current = db.scalar(select(SourceAttribution).where(SourceAttribution.evidence_id == ev.id))
    if source_id is None:
        if current is not None:
            _audit(db, user, "unattribute", current.source_id, request_id, evidence_id=ev.id)
            db.delete(current)
            db.flush()
        return None
    s = _get(db, user, source_id)
    if s.status == "retired":
        raise conflict(f"{s.codename} is retired; new evidence cannot be attributed to it.")
    if current is not None and current.source_id == s.id:
        return source_of(db, user, ev.id)
    if current is not None:
        _audit(db, user, "unattribute", current.source_id, request_id, evidence_id=ev.id)
        db.delete(current)
        db.flush()
    db.add(SourceAttribution(organization_id=s.organization_id, source_id=s.id, evidence_id=ev.id, attributed_by_user_id=user.id))
    _audit(db, user, "attribute", s.id, request_id, evidence_id=ev.id)
    db.flush()
    return source_of(db, user, ev.id)
