"""Argument map of a case. See app/models/argument_map.py.

Structure: a claim is a root. Reasons support a claim or another reason; objections attack a claim, a reason
or a rebuttal; rebuttals answer an objection; evidence (an evidence item on the case) sits under a reason,
objection or rebuttal.

Standing: an objection or rebuttal stands unless one of its own attackers stands (a rebuttal attacks an
objection; an objection attacks a reason or rebuttal). A reason stands unless an objection under it stands.
Verdict for a claim, from its direct reasons and objections that stand:
  supported (reasons, no objections), contested (both), challenged (objections only), unsupported (neither).
Flags: objections nobody has answered; reasons resting on nothing (no evidence and no sub-reasons).
Deletes cascade through subtrees, so deleting a deep node also deletes its children; the ORM relies on the
database cascade, so subtrees are removed explicitly here for SQLite without foreign keys enforced.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.models.argument_map import NODE_KINDS, ArgumentNode
from app.models.evidence import Evidence
from app.models.investigation import Investigation
from app.models.user import User
from app.services import audit_service, evidence_registry_service as registry
from app.services.investigation_service import assert_mutable
from app.services.workspace_errors import conflict, invalid, not_found

MAX_NODES = 300
PARENTS = {
    "claim": (None,),
    "reason": ("claim", "reason"),
    "objection": ("claim", "reason", "rebuttal"),
    "rebuttal": ("objection",),
    "evidence": ("reason", "objection", "rebuttal"),
}


def _nodes(db: Session, inv: Investigation) -> list[ArgumentNode]:
    return list(db.scalars(select(ArgumentNode).where(ArgumentNode.investigation_id == inv.id).order_by(ArgumentNode.created_at)))


def _audit(db: Session, user: AuthenticatedUser, inv: Investigation, action: str, node_id: str, request_id: Optional[str], **meta) -> None:
    audit_service.record(db, action=f"investigation.argument_{action}", actor_user_id=user.id, organization_id=inv.organization_id,
                         target_type="investigation", target_id=inv.id, request_id=request_id, context_metadata={"node_id": node_id, **meta})


def analyse(nodes: list[dict]) -> dict:
    """Standing per node, and a verdict and flags per claim. `nodes` are dicts with id, parent_id, kind."""
    kids: dict[Optional[str], list[dict]] = defaultdict(list)
    for n in nodes:
        kids[n["parent_id"]].append(n)
    standing: dict[str, bool] = {}

    def stands(n: dict) -> bool:
        if n["id"] in standing:
            return standing[n["id"]]
        attackers = [c for c in kids[n["id"]] if (n["kind"] == "objection" and c["kind"] == "rebuttal")
                     or (n["kind"] in ("reason", "rebuttal", "claim") and c["kind"] == "objection")]
        ok = not any(stands(a) for a in attackers)
        standing[n["id"]] = ok
        return ok

    def grounded(n: dict) -> bool:
        return any(c["kind"] in ("evidence", "reason") for c in kids[n["id"]])

    claims = []
    for c in kids[None]:
        reasons = [r for r in kids[c["id"]] if r["kind"] == "reason"]
        objections = [o for o in kids[c["id"]] if o["kind"] == "objection"]
        sr = sum(1 for r in reasons if stands(r))
        so = sum(1 for o in objections if stands(o))
        verdict = "supported" if sr and not so else "contested" if sr and so else "challenged" if so else "unsupported"
        sub: list[dict] = []
        stack = list(kids[c["id"]])
        while stack:
            n = stack.pop()
            sub.append(n)
            stack.extend(kids[n["id"]])
        claims.append({"id": c["id"], "verdict": verdict, "standing_reasons": sr, "standing_objections": so,
                       "unanswered_objections": [n["id"] for n in sub if n["kind"] == "objection" and not any(k["kind"] == "rebuttal" for k in kids[n["id"]])],
                       "ungrounded_reasons": [n["id"] for n in sub if n["kind"] == "reason" and not grounded(n)]})
    for n in nodes:
        stands(n)
    return {"standing": standing, "claims": claims}


def overview(db: Session, user: AuthenticatedUser, inv: Investigation) -> dict:
    rows = _nodes(db, inv)
    ev_ids = {n.evidence_id for n in rows if n.evidence_id}
    evs = {e.id: e for e in db.scalars(select(Evidence).where(Evidence.id.in_(ev_ids)))} if ev_ids else {}
    uids = {n.author_user_id for n in rows if n.author_user_id}
    names = {u.id: (u.display_name or u.username) for u in db.scalars(select(User).where(User.id.in_(uids)))} if uids else {}
    plain = [{"id": n.id, "parent_id": n.parent_id, "kind": n.kind} for n in rows]
    a = analyse(plain)
    out = []
    for n in rows:
        e = evs.get(n.evidence_id or "")
        seen = e is not None and registry.evidence_visible(user, e)
        out.append({"id": n.id, "parent_id": n.parent_id, "kind": n.kind, "text": n.text, "strength": n.strength,
                    "evidence_id": n.evidence_id if seen else None,
                    "evidence_title": e.title if seen else ("Hidden evidence" if n.evidence_id else None),
                    "evidence_grade": f"{e.source_reliability or '?'}{e.info_credibility or '?'}" if seen and (e.source_reliability or e.info_credibility) else None,
                    "standing": a["standing"].get(n.id, True), "author_name": names.get(n.author_user_id or ""), "created_at": n.created_at})
    return {"nodes": out, "claims": a["claims"]}


def _get(db: Session, inv: Investigation, nid: str) -> ArgumentNode:
    n = db.get(ArgumentNode, nid)
    if n is None or n.investigation_id != inv.id:
        raise not_found("Node")
    return n


def _text(v: Optional[str], kind: str) -> str:
    t = (v or "").strip()
    if kind != "evidence" and not t:
        raise invalid("Say what the node claims.")
    if len(t) > 1000:
        raise invalid("The text is longer than 1000 characters.")
    return t


def add(db: Session, user: AuthenticatedUser, inv: Investigation, *, kind: str, parent_id: Optional[str], text: str,
        evidence_id: Optional[str], strength: int, request_id: Optional[str]) -> ArgumentNode:
    assert_mutable(inv)
    if kind not in NODE_KINDS:
        raise invalid(f"Kind must be one of: {', '.join(NODE_KINDS)}.")
    parent = _get(db, inv, parent_id) if parent_id else None
    if (parent.kind if parent else None) not in PARENTS[kind]:
        allowed = " or ".join("nothing (a new claim)" if p is None else f"a {p}" for p in PARENTS[kind])
        raise invalid(f"A {kind} goes under {allowed}.")
    if len(_nodes(db, inv)) >= MAX_NODES:
        raise conflict(f"An argument map holds at most {MAX_NODES} nodes.")
    if not isinstance(strength, int) or not 1 <= strength <= 3:
        raise invalid("Strength is 1 (weak), 2 or 3 (strong).")
    ev = None
    if kind == "evidence":
        if not evidence_id:
            raise invalid("Choose the evidence item.")
        ev = registry.get_evidence_for_user(db, user, evidence_id)
    n = ArgumentNode(organization_id=inv.organization_id, investigation_id=inv.id, parent_id=parent.id if parent else None, kind=kind,
                     text=_text(text, kind), evidence_id=ev.id if ev else None, strength=strength, author_user_id=user.id)
    db.add(n)
    db.flush()
    _audit(db, user, inv, "add", n.id, request_id, kind=kind)
    return n


def update(db: Session, user: AuthenticatedUser, inv: Investigation, nid: str, *, text: Optional[str], strength: Optional[int],
           request_id: Optional[str]) -> ArgumentNode:
    assert_mutable(inv)
    n = _get(db, inv, nid)
    if text is not None:
        n.text = _text(text, n.kind)
    if strength is not None:
        if not 1 <= strength <= 3:
            raise invalid("Strength is 1 (weak), 2 or 3 (strong).")
        n.strength = strength
    db.flush()
    _audit(db, user, inv, "update", n.id, request_id)
    return n


def delete(db: Session, user: AuthenticatedUser, inv: Investigation, nid: str, request_id: Optional[str]) -> int:
    assert_mutable(inv)
    root = _get(db, inv, nid)
    rows = _nodes(db, inv)
    kids: dict[Optional[str], list[ArgumentNode]] = defaultdict(list)
    for r in rows:
        kids[r.parent_id].append(r)
    order, stack = [], [root]
    while stack:
        n = stack.pop()
        order.append(n)
        stack.extend(kids[n.id])
    for n in reversed(order):  # children first
        db.delete(n)
        db.flush()
    _audit(db, user, inv, "delete", root.id, request_id, removed=len(order))
    return len(order)
