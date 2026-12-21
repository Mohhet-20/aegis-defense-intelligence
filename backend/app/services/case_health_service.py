"""Case health, the stale-case radar and the team workload view.

Health is a transparent 0–100 score for a case that is still in progress (draft, open, active, pending
review). It starts at 100 and each problem takes points off, with the reason and the tab where it is fixed:

    overdue (25) · due within 2 days (5) · no owner (15) · idle 14+ days (15; 30+ days: 25)
    overdue tasks (5 each, at most 15) · open challenges (10 each, at most 20)
    untested or unsupported assumptions (5 each, at most 15) · no evidence after 3 days (10)
    a handover not acknowledged for 2+ days (10) · pending review for 7+ days (10)

85 and above is "healthy", 60–84 "watch", below 60 "at risk". Closed and archived cases are not scored.

"Last activity" is the latest of: the case's own update time, any audit record about the case (tasks,
links, analysis, status changes, handovers ...) and its newest note.

Everything is computed on read from grouped queries over the cases the caller can see; nothing is stored.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Iterable, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, Role
from app.models.analysis import AchHypothesis, AchRating, AnalyticChallenge, KeyAssumption
from app.models.audit import AuditRecord
from app.models.case_continuity import InvestigationHandover
from app.models.investigation import Investigation
from app.models.investigation_workspace import InvestigationLink, InvestigationNote, InvestigationStatusHistory, InvestigationTask
from app.models.user import User
from app.services import investigation_service

IN_PROGRESS = ("draft", "open", "active", "pending_review")
PRIORITIES = ("urgent", "high", "normal", "low")
STALE_DAYS = 14
VERY_STALE_DAYS = 30
MAX_LIST = 200


def _aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def grade_of(score: Optional[int]) -> Optional[str]:
    if score is None:
        return None
    return "healthy" if score >= 85 else "watch" if score >= 60 else "at_risk"


def _grouped_count(db: Session, model, ids: list[str], *conds) -> dict[str, int]:
    rows = db.execute(select(model.investigation_id, func.count()).where(model.investigation_id.in_(ids), *conds)
                      .group_by(model.investigation_id))
    return {i: int(n) for i, n in rows}


def last_activity(db: Session, invs: list[Investigation]) -> dict[str, datetime]:
    ids = [i.id for i in invs]
    out = {i.id: _aware(i.updated_at) for i in invs}
    if not ids:
        return out
    for table_rows in (
        db.execute(select(AuditRecord.target_id, func.max(AuditRecord.created_at))
                   .where(AuditRecord.target_type == "investigation", AuditRecord.target_id.in_(ids))
                   .group_by(AuditRecord.target_id)),
        db.execute(select(InvestigationNote.investigation_id, func.max(InvestigationNote.created_at))
                   .where(InvestigationNote.investigation_id.in_(ids)).group_by(InvestigationNote.investigation_id)),
    ):
        for inv_id, at in table_rows:
            at = _aware(at)
            if at and (out.get(inv_id) is None or at > out[inv_id]):
                out[inv_id] = at
    return out


def compute_many(db: Session, invs: Iterable[Investigation], now: Optional[datetime] = None) -> dict[str, dict]:
    """{investigation_id: {"score", "grade", "factors": [...], "last_activity_at", "idle_days"}}."""
    invs = list(invs)
    now = now or datetime.now(timezone.utc)
    today = now.date()
    ids = [i.id for i in invs]
    if not ids:
        return {}
    activity = last_activity(db, invs)
    overdue_tasks = _grouped_count(db, InvestigationTask, ids, InvestigationTask.done_at.is_(None),
                                   InvestigationTask.due_date.is_not(None), InvestigationTask.due_date < today)
    challenges = _grouped_count(db, AnalyticChallenge, ids, AnalyticChallenge.status == "open")
    weak = _grouped_count(db, KeyAssumption, ids, KeyAssumption.status.in_(("untested", "unsupported")))
    evidence = _grouped_count(db, InvestigationLink, ids, InvestigationLink.record_type == "evidence")
    stale_handover = _grouped_count(db, InvestigationHandover, ids, InvestigationHandover.status == "pending",
                                    InvestigationHandover.created_at < now - timedelta(days=2))
    review_since: dict[str, datetime] = {}
    for inv_id, at in db.execute(select(InvestigationStatusHistory.investigation_id, func.max(InvestigationStatusHistory.created_at))
                                 .where(InvestigationStatusHistory.investigation_id.in_(ids),
                                        InvestigationStatusHistory.to_status == "pending_review")
                                 .group_by(InvestigationStatusHistory.investigation_id)):
        review_since[inv_id] = _aware(at)

    out: dict[str, dict] = {}
    for inv in invs:
        last = activity.get(inv.id)
        idle = (now - last).days if last else None
        if inv.status not in IN_PROGRESS:
            out[inv.id] = {"score": None, "grade": None, "factors": [], "last_activity_at": last, "idle_days": idle}
            continue
        factors: list[dict] = []

        def add(key: str, impact: int, label: str, detail: str, tab: str) -> None:
            factors.append({"key": key, "impact": -impact, "label": label, "detail": detail, "tab": tab})

        if inv.due_date and inv.due_date < today:
            add("overdue", 25, "Overdue", f"Due {(today - inv.due_date).days} day(s) ago ({inv.due_date.isoformat()}).", "overview")
        elif inv.due_date and inv.due_date <= today + timedelta(days=2):
            add("due_soon", 5, "Due soon", f"Due {inv.due_date.isoformat()}.", "overview")
        if not inv.assigned_user_id:
            add("no_owner", 15, "No owner", "Nobody is assigned to the case.", "overview")
        if idle is not None and idle >= VERY_STALE_DAYS:
            add("idle", 25, "Idle", f"No activity for {idle} days.", "notes")
        elif idle is not None and idle >= STALE_DAYS:
            add("idle", 15, "Idle", f"No activity for {idle} days.", "notes")
        n = overdue_tasks.get(inv.id, 0)
        if n:
            add("overdue_tasks", min(15, 5 * n), "Overdue tasks", f"{n} open task(s) past their due date.", "overview")
        n = challenges.get(inv.id, 0)
        if n:
            add("open_challenges", min(20, 10 * n), "Unanswered challenges", f"{n} analytic challenge(s) waiting for an answer.", "analysis")
        n = weak.get(inv.id, 0)
        if n:
            add("weak_assumptions", min(15, 5 * n), "Unchecked assumptions", f"{n} key assumption(s) untested or unsupported.", "analysis")
        created = _aware(inv.created_at)
        if not evidence.get(inv.id) and created and now - created > timedelta(days=3):
            add("no_evidence", 10, "No evidence", "No evidence is linked to the case.", "evidence")
        if stale_handover.get(inv.id):
            add("handover", 10, "Handover not acknowledged", "A handover has waited more than 2 days.", "overview")
        since = review_since.get(inv.id)
        if inv.status == "pending_review" and since and now - since > timedelta(days=7):
            add("review_stuck", 10, "Review waiting", f"Pending review for {(now - since).days} days.", "notes")
        score = max(0, 100 + sum(f["impact"] for f in factors))
        out[inv.id] = {"score": score, "grade": grade_of(score), "factors": factors, "last_activity_at": last, "idle_days": idle}
    return out


def compute(db: Session, inv: Investigation) -> dict:
    return compute_many(db, [inv])[inv.id]


def snapshot(db: Session, inv: Investigation) -> dict:
    """The state of a case at handover, kept with the brief (JSON-safe)."""
    health = compute(db, inv)
    open_tasks = db.scalar(select(func.count()).select_from(InvestigationTask).where(
        InvestigationTask.investigation_id == inv.id, InvestigationTask.done_at.is_(None))) or 0
    leader = None
    hyps = list(db.scalars(select(AchHypothesis).where(AchHypothesis.investigation_id == inv.id, AchHypothesis.status != "rejected")))
    if hyps and db.scalar(select(func.count()).select_from(AchRating).where(AchRating.investigation_id == inv.id)):
        from app.services import analysis_service
        m = analysis_service.matrix(db, inv)
        leader = next((h["title"] for h in m["hypotheses"] if h["id"] == m["summary"]["least_inconsistent"]), None)
    return {
        "status": inv.status, "priority": inv.priority, "due_date": inv.due_date.isoformat() if inv.due_date else None,
        "health_score": health["score"], "health_factors": [f["label"] for f in health["factors"]],
        "open_tasks": int(open_tasks),
        "open_challenges": int(db.scalar(select(func.count()).select_from(AnalyticChallenge).where(
            AnalyticChallenge.investigation_id == inv.id, AnalyticChallenge.status == "open")) or 0),
        "weak_assumptions": int(db.scalar(select(func.count()).select_from(KeyAssumption).where(
            KeyAssumption.investigation_id == inv.id, KeyAssumption.status.in_(("untested", "unsupported")))) or 0),
        "leading_hypothesis": leader,
    }


# ---- stale radar and workload ------------------------------------------------------------------

def _visible_in_progress(db: Session, user: AuthenticatedUser) -> list[Investigation]:
    stmt = investigation_service.list_investigations_query(user.organization_id, user=user)
    return list(db.scalars(stmt.where(Investigation.status.in_(IN_PROGRESS)).order_by(None)))


def _names(db: Session, ids: Iterable[Optional[str]]) -> dict[str, str]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return {u.id: (u.display_name or u.username) for u in db.scalars(select(User).where(User.id.in_(ids)))}


def stale(db: Session, user: AuthenticatedUser, *, days: int, mine: bool) -> dict:
    invs = _visible_in_progress(db, user)
    if mine:
        invs = [i for i in invs if i.assigned_user_id == user.id]
    health = compute_many(db, invs)
    rows = [(i, health[i.id]) for i in invs if health[i.id]["idle_days"] is not None and health[i.id]["idle_days"] >= days]
    rows.sort(key=lambda r: (-r[1]["idle_days"], PRIORITIES.index(r[0].priority) if r[0].priority in PRIORITIES else 9))
    names = _names(db, (i.assigned_user_id for i, _ in rows))
    buckets = {"14_29": 0, "30_59": 0, "60_plus": 0}
    for _, h in rows:
        d = h["idle_days"]
        buckets["60_plus" if d >= 60 else "30_59" if d >= 30 else "14_29"] += 1
    return {
        "days": days, "total": len(rows), "in_progress": len(invs), "buckets": buckets,
        "items": [{
            "id": i.id, "title": i.title, "status": i.status, "priority": i.priority, "due_date": i.due_date,
            "assigned_user_id": i.assigned_user_id, "assignee_name": names.get(i.assigned_user_id or ""),
            "last_activity_at": h["last_activity_at"], "idle_days": h["idle_days"], "health_score": h["score"],
            "health_grade": h["grade"],
        } for i, h in rows[:MAX_LIST]],
    }


def workload(db: Session, user: AuthenticatedUser) -> dict:
    now = datetime.now(timezone.utc)
    today: date = now.date()
    week = today + timedelta(days=7)
    invs = _visible_in_progress(db, user)
    health = compute_many(db, invs, now)
    ids = [i.id for i in invs]
    tasks = list(db.scalars(select(InvestigationTask).where(InvestigationTask.investigation_id.in_(ids),
                                                             InvestigationTask.done_at.is_(None)))) if ids else []
    pending = list(db.scalars(select(InvestigationHandover).where(InvestigationHandover.investigation_id.in_(ids),
                                                                   InvestigationHandover.status == "pending"))) if ids else []

    def blank() -> dict:
        return {"open_cases": 0, "by_priority": {p: 0 for p in PRIORITIES}, "overdue_cases": 0, "due_this_week": 0,
                "at_risk_cases": 0, "stale_cases": 0, "open_tasks": 0, "overdue_tasks": 0, "pending_handovers": 0}

    per: dict[str, dict] = defaultdict(blank)
    unassigned = blank()
    for inv in invs:
        row = per[inv.assigned_user_id] if inv.assigned_user_id else unassigned
        row["open_cases"] += 1
        if inv.priority in row["by_priority"]:
            row["by_priority"][inv.priority] += 1
        if inv.due_date and inv.due_date < today:
            row["overdue_cases"] += 1
        elif inv.due_date and inv.due_date <= week:
            row["due_this_week"] += 1
        h = health[inv.id]
        if h["grade"] == "at_risk":
            row["at_risk_cases"] += 1
        if h["idle_days"] is not None and h["idle_days"] >= STALE_DAYS:
            row["stale_cases"] += 1
    for t in tasks:
        if t.assignee_user_id:
            per[t.assignee_user_id]["open_tasks"] += 1
            if t.due_date and t.due_date < today:
                per[t.assignee_user_id]["overdue_tasks"] += 1
    for h in pending:
        if h.to_user_id:
            per[h.to_user_id]["pending_handovers"] += 1

    staff = list(db.scalars(select(User).where(User.organization_id == user.organization_id, User.is_active.is_(True),
                                               User.role != Role.VIEWER.value)))
    people_ids = {u.id for u in staff} | set(per)
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(people_ids)))} if people_ids else {}
    people = []
    for uid in people_ids:
        u = users.get(uid)
        if u is None:
            continue
        row = per[uid] if uid in per else blank()
        people.append({"user_id": uid, "name": u.display_name or u.username, "role": u.role, **row})
    people.sort(key=lambda p: (-p["open_cases"], -p["open_tasks"], p["name"].lower()))
    return {"people": people, "unassigned": unassigned, "stale_days": STALE_DAYS,
            "totals": {"open_cases": len(invs), "open_tasks": len(tasks)}}
