"""Finished intelligence products, with coordination and alternative views.

A product belongs to a case. It has a title, a bottom line up front, a body, the case's key judgments it
carries (by id; their current wording and probability are shown), a handling marking (unclassified, internal,
restricted) and a status:

- *draft*: the author writes it; it can be deleted.
- *coordination*: named colleagues who can open the case are asked to concur, concur with a comment, or not
  concur (a reason is required). Changing the text, the marking or the judgments starts a new version: earlier
  answers stay on record but no longer count, and the coordinators are asked again.
- *published*: once every coordinator has answered the current version. Non-concurrences are published with
  the product as alternative views. A published product cannot change; it can be withdrawn with a reason.

Reading needs `investigation:read` on the case; writing `investigation:manage`. Coordinators are notified
(kind `investigation_product`). Every step is audited on the product (`product.*`).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, Role
from app.models.investigation import Investigation
from app.models.products import POSITIONS, PRODUCT_MARKINGS, PRODUCT_STATUSES, IntelProduct, ProductCoordination
from app.models.tradecraft import KeyJudgment
from app.models.user import User
from app.services import audit_service, collaboration_notice_service as notices, investigation_service
from app.services.investigation_service import assert_mutable
from app.services.judgment_service import term_for
from app.services.workspace_errors import WorkspaceError, conflict, forbidden, invalid, not_found

MAX_PER_CASE = 50
MAX_COORDINATORS = 10
CONTENT = ("title", "bluf", "body", "marking", "judgment_ids")


def _audit(db: Session, user: AuthenticatedUser, p: IntelProduct, action: str, request_id: Optional[str], **meta) -> None:
    audit_service.record(db, action=f"product.{action}", actor_user_id=user.id, organization_id=p.organization_id,
                         target_type="intel_product", target_id=p.id, request_id=request_id,
                         context_metadata={"investigation_id": p.investigation_id, "version": p.version, **meta})


def _text(value: Optional[str], field: str, limit: int, required: bool = False) -> str:
    v = (value or "").strip()
    if required and not v:
        raise invalid(f"{field} is required.")
    if len(v) > limit:
        raise invalid(f"{field} is longer than {limit} characters.")
    return v


def _names(db: Session, ids: Iterable[Optional[str]]) -> dict[str, str]:
    ids = {i for i in ids if i}
    return {u.id: (u.display_name or u.username) for u in db.scalars(select(User).where(User.id.in_(ids)))} if ids else {}


def _get(db: Session, user: AuthenticatedUser, pid: str) -> tuple[IntelProduct, Investigation]:
    p = db.get(IntelProduct, pid)
    if p is None or p.organization_id != user.organization_id:
        raise not_found("Product")
    try:
        inv = investigation_service.get_accessible(db, user, p.investigation_id)
    except WorkspaceError:
        raise not_found("Product") from None  # a product on a case the caller cannot open does not exist for them
    return p, inv


def _judgments(db: Session, inv: Investigation, ids: list[str]) -> list[str]:
    ids = list(dict.fromkeys(ids or []))
    if len(ids) > 30:
        raise invalid("A product carries at most 30 key judgments.")
    if not ids:
        return []
    found = {j.id for j in db.scalars(select(KeyJudgment).where(KeyJudgment.id.in_(ids), KeyJudgment.investigation_id == inv.id,
                                                              KeyJudgment.status != "withdrawn"))}
    if set(ids) - found:
        raise invalid("Key judgments must be this case's open or resolved judgments.")
    return ids


def _marking(m: str) -> str:
    if m not in PRODUCT_MARKINGS:
        raise invalid(f"Marking must be one of: {', '.join(PRODUCT_MARKINGS)}.")
    return m


def serialize(db: Session, user: AuthenticatedUser, p: IntelProduct, inv: Investigation) -> dict:
    js = {j.id: j for j in db.scalars(select(KeyJudgment).where(KeyJudgment.id.in_(p.judgment_ids or [])))} if p.judgment_ids else {}
    rows = list(db.scalars(select(ProductCoordination).where(ProductCoordination.product_id == p.id)
                           .order_by(ProductCoordination.created_at)))
    names = _names(db, [p.author_user_id, p.published_by_user_id, *(p.coordinator_ids or []), *(r.user_id for r in rows)])
    current = {r.user_id: r for r in rows if r.version == p.version}
    coordination = [{"user_id": uid, "name": names.get(uid, "Former member"),
                     "position": current[uid].position if uid in current else None,
                     "comment": current[uid].comment if uid in current else "",
                     "answered_at": current[uid].updated_at if uid in current else None} for uid in p.coordinator_ids or []]
    return {
        "id": p.id, "investigation_id": inv.id, "investigation_title": inv.title, "title": p.title, "bluf": p.bluf, "body": p.body,
        "marking": p.marking, "status": p.status, "version": p.version, "author_user_id": p.author_user_id,
        "author_name": names.get(p.author_user_id or ""), "published_at": p.published_at,
        "published_by_name": names.get(p.published_by_user_id or ""),
        "judgments": [{"id": j.id, "statement": j.statement, "probability": j.probability, "term": term_for(j.probability),
                       "confidence": j.confidence, "status": j.status, "outcome": j.outcome}
                      for j in (js[i] for i in p.judgment_ids or [] if i in js)],
        "coordination": coordination,
        "alternative_views": [{"name": c["name"], "comment": c["comment"]} for c in coordination if c["position"] == "non_concur"],
        "ready_to_publish": p.status == "coordination" and bool(coordination) and all(c["position"] for c in coordination),
        "earlier_answers": sum(1 for r in rows if r.version != p.version),
        "awaiting_me": p.status == "coordination" and user.id in (p.coordinator_ids or []) and user.id not in current,
        "created_at": p.created_at, "updated_at": p.updated_at,
    }


def list_products(db: Session, user: AuthenticatedUser, *, status: Optional[str] = None, investigation_id: Optional[str] = None) -> list[dict]:
    if status and status not in PRODUCT_STATUSES:
        raise invalid("Unknown status.")
    visible = {i.id: i for i in db.scalars(investigation_service.list_investigations_query(user.organization_id, user=user).order_by(None))}
    stmt = select(IntelProduct).where(IntelProduct.organization_id == user.organization_id, IntelProduct.investigation_id.in_(list(visible)))
    if status:
        stmt = stmt.where(IntelProduct.status == status)
    if investigation_id:
        stmt = stmt.where(IntelProduct.investigation_id == investigation_id)
    rows = list(db.scalars(stmt.order_by(IntelProduct.updated_at.desc()).limit(300)))
    out = [serialize(db, user, p, visible[p.investigation_id]) for p in rows]
    out.sort(key=lambda x: (not x["awaiting_me"], x["status"] != "coordination", x["status"] != "draft"))
    return out


def one(db: Session, user: AuthenticatedUser, pid: str) -> dict:
    p, inv = _get(db, user, pid)
    return serialize(db, user, p, inv)


def create(db: Session, user: AuthenticatedUser, *, investigation_id: str, title: str, bluf: str, body: str, marking: str,
           judgment_ids: list[str], request_id: Optional[str]) -> IntelProduct:
    inv = investigation_service.get_accessible(db, user, investigation_id)
    assert_mutable(inv)
    if len(list(db.scalars(select(IntelProduct.id).where(IntelProduct.investigation_id == inv.id)))) >= MAX_PER_CASE:
        raise conflict(f"A case holds at most {MAX_PER_CASE} products.")
    p = IntelProduct(organization_id=inv.organization_id, investigation_id=inv.id, title=_text(title, "Title", 300, True),
                     bluf=_text(bluf, "Bottom line", 2000), body=_text(body, "Body", 20000), marking=_marking(marking), status="draft",
                     version=1, judgment_ids=_judgments(db, inv, judgment_ids), coordinator_ids=[], author_user_id=user.id)
    db.add(p)
    db.flush()
    _audit(db, user, p, "create", request_id)
    return p


def update(db: Session, user: AuthenticatedUser, pid: str, fields: dict, request_id: Optional[str]) -> IntelProduct:
    p, inv = _get(db, user, pid)
    assert_mutable(inv)
    if p.status not in ("draft", "coordination"):
        raise conflict("A published or withdrawn product cannot change.")
    changed = []
    if fields.get("title") is not None and fields["title"].strip() != p.title:
        p.title = _text(fields["title"], "Title", 300, True)
        changed.append("title")
    if fields.get("bluf") is not None and fields["bluf"].strip() != p.bluf:
        p.bluf = _text(fields["bluf"], "Bottom line", 2000)
        changed.append("bluf")
    if fields.get("body") is not None and fields["body"].strip() != p.body:
        p.body = _text(fields["body"], "Body", 20000)
        changed.append("body")
    if fields.get("marking") is not None and fields["marking"] != p.marking:
        p.marking = _marking(fields["marking"])
        changed.append("marking")
    if fields.get("judgment_ids") is not None:
        ids = _judgments(db, inv, fields["judgment_ids"])
        if ids != list(p.judgment_ids or []):
            p.judgment_ids = ids
            changed.append("judgment_ids")
    if not changed:
        raise invalid("Nothing to change.")
    if p.status == "coordination":
        p.version += 1
        _ask(db, user, p, inv, again=True)
    _audit(db, user, p, "update", request_id, fields=changed)
    db.flush()
    return p


def _ask(db: Session, user: AuthenticatedUser, p: IntelProduct, inv: Investigation, again: bool = False) -> None:
    people = list(db.scalars(select(User).where(User.id.in_(p.coordinator_ids or []))))
    actor = notices._actor_name(db, user.id)
    notices._notify(db, inv, people, actor_user_id=user.id, kind="investigation_product",
                    title=f"{'Revised: ' if again else ''}coordinate “{p.title}”"[:300],
                    body=f"{actor} asks you to concur or not with version {p.version} of “{p.title}”.",
                    link=f"/products/{p.id}")


def send_for_coordination(db: Session, user: AuthenticatedUser, pid: str, user_ids: list[str], request_id: Optional[str]) -> IntelProduct:
    p, inv = _get(db, user, pid)
    assert_mutable(inv)
    if p.status not in ("draft", "coordination"):
        raise conflict("Only a draft or a product in coordination can be sent for coordination.")
    ids = list(dict.fromkeys(user_ids or []))
    if not ids:
        raise invalid("Name at least one coordinator.")
    if len(ids) > MAX_COORDINATORS:
        raise invalid(f"At most {MAX_COORDINATORS} coordinators.")
    people = {u.id: u for u in db.scalars(select(User).where(User.id.in_(ids)))}
    for uid in ids:
        u = people.get(uid)
        if u is None or u.organization_id != p.organization_id or not u.is_active or u.role == Role.VIEWER.value:
            raise invalid("Coordinators must be active members who can manage investigations.")
        if uid in (user.id, p.author_user_id):
            raise invalid("The author cannot coordinate their own product.")
        if not notices.can_see(db, u, inv):
            raise invalid(f"{u.display_name or u.username} cannot open this case.")
    new = [i for i in ids if i not in (p.coordinator_ids or [])]
    if p.status == "coordination" and not new and set(ids) == set(p.coordinator_ids or []):
        raise invalid("Nothing to change.")
    p.coordinator_ids = ids
    p.status = "coordination"
    _ask(db, user, p, inv)
    _audit(db, user, p, "coordinate", request_id, coordinators=ids)
    db.flush()
    return p


def respond(db: Session, user: AuthenticatedUser, pid: str, *, position: str, comment: str, request_id: Optional[str]) -> IntelProduct:
    p, inv = _get(db, user, pid)
    if p.status != "coordination":
        raise conflict("This product is not in coordination.")
    if user.id not in (p.coordinator_ids or []):
        raise forbidden("You are not a coordinator of this product.")
    if position not in POSITIONS:
        raise invalid(f"Position must be one of: {', '.join(POSITIONS)}.")
    comment = _text(comment, "Comment", 4000)
    if position != "concur" and not comment:
        raise invalid("Say why: a comment is required unless you simply concur.")
    row = db.scalar(select(ProductCoordination).where(ProductCoordination.product_id == p.id, ProductCoordination.user_id == user.id,
                                                      ProductCoordination.version == p.version))
    if row is None:
        db.add(ProductCoordination(organization_id=p.organization_id, product_id=p.id, user_id=user.id, version=p.version,
                                   position=position, comment=comment))
    else:
        row.position, row.comment = position, comment
    if p.author_user_id:
        author = db.get(User, p.author_user_id)
        if author:
            notices._notify(db, inv, [author], actor_user_id=user.id, kind="investigation_product",
                            title=f"{notices._actor_name(db, user.id)}: {position.replace('_', ' ')} on “{p.title}”"[:300],
                            body=comment or "No comment.", link=f"/products/{p.id}")
    _audit(db, user, p, "respond", request_id, position=position)
    db.flush()
    return p


def publish(db: Session, user: AuthenticatedUser, pid: str, request_id: Optional[str]) -> IntelProduct:
    p, inv = _get(db, user, pid)
    assert_mutable(inv)
    if p.status == "draft":
        raise conflict("Send the product for coordination first.")
    if p.status != "coordination":
        raise conflict("Only a product in coordination can be published.")
    answered = {r.user_id for r in db.scalars(select(ProductCoordination).where(ProductCoordination.product_id == p.id,
                                                                                 ProductCoordination.version == p.version))}
    waiting = [u for u in p.coordinator_ids or [] if u not in answered]
    if waiting:
        raise conflict(f"{len(waiting)} coordinator(s) have not answered version {p.version}.")
    p.status, p.published_at, p.published_by_user_id = "published", datetime.now(timezone.utc), user.id
    _audit(db, user, p, "publish", request_id)
    db.flush()
    return p


def withdraw(db: Session, user: AuthenticatedUser, pid: str, reason: str, request_id: Optional[str]) -> IntelProduct:
    p, _ = _get(db, user, pid)
    if p.status != "published":
        raise conflict("Only a published product can be withdrawn.")
    reason = _text(reason, "Reason", 1000, True)
    p.status = "withdrawn"
    _audit(db, user, p, "withdraw", request_id, reason=reason)
    db.flush()
    return p


def delete(db: Session, user: AuthenticatedUser, pid: str, request_id: Optional[str]) -> None:
    p, _ = _get(db, user, pid)
    if p.status != "draft":
        raise conflict("Only a draft can be deleted.")
    _audit(db, user, p, "delete", request_id, title=p.title[:100])
    db.delete(p)
    db.flush()


def markdown(db: Session, user: AuthenticatedUser, pid: str, request_id: Optional[str]) -> tuple[str, str]:
    p, inv = _get(db, user, pid)
    d = serialize(db, user, p, inv)
    banner = p.marking.upper()
    out = [banner, "", f"# {p.title}", ""]
    out.append(f"_{'Published ' + p.published_at.strftime('%Y-%m-%d') if p.published_at else p.status.capitalize()}, version {p.version}; "
               f"from case “{inv.title}”._")
    if p.status == "withdrawn":
        out += ["", "**WITHDRAWN.**"]
    if p.bluf:
        out += ["", "## Bottom line", "", p.bluf]
    if d["judgments"]:
        out += ["", "## Key judgments", ""]
        for j in d["judgments"]:
            s = j["statement"].rstrip(".")
            out.append(f"- We judge it {j['term']} ({j['probability']}%, {j['confidence']} confidence) that {s[0].lower() + s[1:]}.")
    if p.body:
        out += ["", "## Discussion", "", p.body]
    if d["coordination"]:
        out += ["", "## Coordination", ""]
        for c in d["coordination"]:
            out.append(f"- {c['name']}: {(c['position'] or 'not yet answered').replace('_', ' ')}"
                       + (f" ({c['comment']})" if c["comment"] and c["position"] == "concur_with_comment" else ""))
    if d["alternative_views"]:
        out += ["", "## Alternative views", ""]
        for v in d["alternative_views"]:
            out += [f"**{v['name']}** does not concur:", "", v["comment"], ""]
    out += ["", banner, ""]
    _audit(db, user, p, "export", request_id)
    slug = "".join(ch if ch.isalnum() else "-" for ch in p.title.lower()).strip("-")[:60] or "product"
    return "\n".join(out), f"product-{slug}-v{p.version}.md"
