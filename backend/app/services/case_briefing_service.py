"""Case briefing, redaction and side-by-side comparison.

Briefing: a bottom-line-up-front brief assembled from what the case already holds (no generated prose):
status and health, the leading hypothesis, key assumptions, decisions in force, open challenges, evidence
with its source grade, open tasks, the requirements it answers and the latest handover. Returned as
sections and as Markdown.

Redaction: before a brief leaves the platform, terms and patterns can be blacked out: names of people in
the organization, e-mail addresses, phone numbers, coordinates, record ids and any listed terms. The preview
returns the text split into kept and redacted pieces, and counts per category; the final download is
audited (``investigation.briefing_export``) with the categories and counts, never the redacted text.

Comparison: two or three cases side by side, with what they share (tags, evidence, linked records,
people, requirements).
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.models.analysis import AnalyticChallenge, KeyAssumption
from app.models.case_continuity import InvestigationDecision, InvestigationHandover
from app.models.evidence import Evidence
from app.models.investigation import Investigation
from app.models.investigation_workspace import InvestigationMember, InvestigationTask
from app.models.user import User
from app.services import (
    analysis_service, audit_service, case_health_service, chronology_service, evidence_registry_service as registry,
    investigation_links_service as links, investigation_service, judgment_service, requirements_service,
)
from app.services.workspace_errors import invalid

PATTERNS = {
    "email": re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"),
    # International (+44 20 7946 0958) or North American ((555) 010-4477, 555-010-4477) numbers; not dates.
    "phone": re.compile(r"(?<![\w+])(?:\+\d{1,3}[ .-]?(?:\(\d{1,4}\)[ .-]?)?\d{1,4}(?:[ .-]\d{2,4}){1,4}|\(\d{3}\)[ .-]?\d{3}[ .-]\d{4}|\d{3}[.-]\d{3}[.-]\d{4})\b"),
    "coordinates": re.compile(r"-?\d{1,2}\.\d{3,}\s*,\s*-?\d{1,3}\.\d{3,}"),
    "record_id": re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I),
}
CATEGORY_LABEL = {"person": "People", "email": "E-mail addresses", "phone": "Phone numbers", "coordinates": "Coordinates",
                  "record_id": "Record ids", "term": "Listed terms"}
MAX_TERMS = 50
ASSUMPTION_ORDER = {"unsupported": 0, "untested": 1, "caveated": 2, "supported": 3}


def _names(db: Session, ids) -> dict[str, str]:
    ids = {i for i in ids if i}
    return {u.id: (u.display_name or u.username) for u in db.scalars(select(User).where(User.id.in_(ids)))} if ids else {}


def _visible_evidence(db: Session, user: AuthenticatedUser, inv: Investigation) -> list[Evidence]:
    return [r["row"] for r in links.effective_records(db, inv)
            if r["record_type"] == "evidence" and r["row"] is not None and registry.evidence_visible(user, r["row"])]


# ---- briefing ----------------------------------------------------------------------------------

def briefing(db: Session, user: AuthenticatedUser, inv: Investigation) -> dict:
    health = case_health_service.compute(db, inv)
    names = _names(db, [inv.assigned_user_id])
    matrix = analysis_service.matrix(db, inv)
    leader = next((h for h in matrix["hypotheses"] if h["id"] == matrix["summary"]["least_inconsistent"]), None)
    assumptions = sorted(db.scalars(select(KeyAssumption).where(KeyAssumption.investigation_id == inv.id)),
                         key=lambda a: (ASSUMPTION_ORDER.get(a.status, 9), a.created_at))
    decisions = list(db.scalars(select(InvestigationDecision).where(InvestigationDecision.investigation_id == inv.id,
                                                                    InvestigationDecision.status == "active")
                                .order_by(InvestigationDecision.created_at)))
    challenges = list(db.scalars(select(AnalyticChallenge).where(AnalyticChallenge.investigation_id == inv.id,
                                                                 AnalyticChallenge.status == "open")))
    tasks = list(db.scalars(select(InvestigationTask).where(InvestigationTask.investigation_id == inv.id,
                                                            InvestigationTask.done_at.is_(None))
                            .order_by(InvestigationTask.due_date.is_(None), InvestigationTask.due_date)))
    evidence = _visible_evidence(db, user, inv)
    reqs = requirements_service.for_investigation(db, user, inv)
    handover = db.scalar(select(InvestigationHandover).where(InvestigationHandover.investigation_id == inv.id,
                                                             InvestigationHandover.status != "cancelled")
                         .order_by(InvestigationHandover.created_at.desc()).limit(1))

    bluf = [f"Status: {inv.status.replace('_', ' ')}; priority {inv.priority}; owner {names.get(inv.assigned_user_id or '', 'none')}"
            + (f"; due {inv.due_date.isoformat()}" if inv.due_date else "") + "."]
    if health["score"] is not None:
        bluf.append(f"Health {health['score']}/100 ({health['grade'].replace('_', ' ')})"
                    + (": " + "; ".join(f["label"].lower() for f in health["factors"]) if health["factors"] else "") + ".")
    if leader:
        bluf.append(f"Leading hypothesis: {leader['title']} (weighted inconsistency {leader['score']['inconsistency']}).")
    elif matrix["hypotheses"]:
        bluf.append("The competing hypotheses are not yet separated by the evidence.")
    if challenges:
        bluf.append(f"{len(challenges)} analytic challenge(s) unanswered.")

    sections = [{"key": "bluf", "heading": "Bottom line up front", "lines": bluf}]
    if inv.description or inv.purpose:
        sections.append({"key": "context", "heading": "Context", "lines": [x for x in (inv.purpose, inv.description) if x]})
    judgments = [j for j in judgment_service.list_for_case(db, inv) if j["status"] == "open"]
    if judgments:
        sections.append({"key": "judgments", "heading": "Key judgments", "lines": [
            f"We judge it {j['term']} ({j['probability']}%, {j['confidence']} confidence) that {j['statement'][0].lower() + j['statement'][1:]}"
            .rstrip(".") + "." for j in judgments]})
    if matrix["hypotheses"]:
        rank = {hid: n for n, hid in enumerate(matrix["ranking"])}
        sections.append({"key": "hypotheses", "heading": "Hypotheses (least evidence against first)", "lines": [
            f"{h['title']}: inconsistency {h['score']['inconsistency']}" + (" (rejected)" if h["status"] == "rejected" else "")
            for h in sorted(matrix["hypotheses"], key=lambda h: rank.get(h["id"], 99))]})
    if assumptions:
        sections.append({"key": "assumptions", "heading": "Key assumptions", "lines": [
            f"[{a.status}] {a.statement}" + (f" (wrong if: {a.wrong_if})" if a.wrong_if else "") for a in assumptions]})
    if decisions:
        sections.append({"key": "decisions", "heading": "Decisions in force", "lines": [
            f"{d.title}: {d.decision}" + (f" (because {d.rationale})" if d.rationale else "") for d in decisions]})
    if challenges:
        sections.append({"key": "challenges", "heading": "Open challenges", "lines": [c.body for c in challenges]})
    chron = chronology_service.chronology(db, user, inv)
    if chron["entries"]:
        def when(e):
            fmt = "%Y-%m-%d %H:%M"
            return e["starts_at"].strftime(fmt) + (f" to {e['ends_at'].strftime(fmt)}" if e["ends_at"] else "")
        lines = [f"{when(e)} UTC: {e['title']}" + (f" ({e['location']})" if e["location"] else "") + f" [{e['certainty']}]"
                 for e in chron["entries"][:30]]
        if len(chron["entries"]) > 30:
            lines.append(f"... and {len(chron['entries']) - 30} more entries.")
        lines.extend(f"Conflict ({c['kind']}): {c['message']}" for c in chron["conflicts"])
        sections.append({"key": "chronology", "heading": "Chronology", "lines": lines})
    if evidence:
        sections.append({"key": "evidence", "heading": "Evidence", "lines": [
            f"{e.title} ({e.evidence_type}; {e.review_status.replace('_', ' ')}"
            + (f"; graded {analysis_service.grade_of(e)}" if analysis_service.grade_of(e) else "; not graded") + ")" for e in evidence]})
    if tasks:
        sections.append({"key": "tasks", "heading": "Open tasks", "lines": [
            t.title + (f" (due {t.due_date.isoformat()})" if t.due_date else "") for t in tasks]})
    if reqs:
        sections.append({"key": "requirements", "heading": "Intelligence requirements served", "lines": [
            f"{r['code']} [{r['status'].replace('_', ' ')}]: {r['question']}" for r in reqs]})
    if handover:
        sections.append({"key": "handover", "heading": "Latest handover", "lines": [x for x in (
            handover.summary, f"Next steps: {handover.next_steps}" if handover.next_steps else "",
            f"Risks: {handover.risks}" if handover.risks else "") if x]})

    generated = datetime.now(timezone.utc)
    md = [f"# {inv.title}", f"_Case briefing generated {generated.strftime('%Y-%m-%d %H:%M UTC')} from the case record._", ""]
    for s in sections:
        md.append(f"## {s['heading']}")
        md.extend(f"- {line}" for line in s["lines"])
        md.append("")
    return {"investigation_id": inv.id, "title": inv.title, "generated_at": generated, "sections": sections,
            "markdown": "\n".join(md).rstrip() + "\n"}


# ---- redaction ---------------------------------------------------------------------------------

def _people_terms(db: Session, org: str) -> list[str]:
    out = set()
    for u in db.scalars(select(User).where(User.organization_id == org)):
        for name in (u.display_name, u.username):
            if name and len(name.strip()) >= 3:
                out.add(name.strip())
    return sorted(out, key=len, reverse=True)


def redact(db: Session, user: AuthenticatedUser, text: str, *, categories: list[str], terms: list[str]) -> dict:
    """Splits `text` into kept and redacted pieces: {"pieces": [{"text", "category"|None}], "counts", "redacted_text"}."""
    unknown = [c for c in categories if c not in CATEGORY_LABEL or c == "term"]
    if unknown:
        raise invalid(f"Unknown redaction categories: {', '.join(unknown)}")
    terms = [t.strip() for t in terms if t and t.strip()]
    if len(terms) > MAX_TERMS or any(len(t) > 100 for t in terms):
        raise invalid(f"At most {MAX_TERMS} terms of up to 100 characters.")
    spans: list[tuple[int, int, str]] = []
    if "person" in categories:
        for name in _people_terms(db, user.organization_id):
            spans += [(m.start(), m.end(), "person") for m in re.finditer(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text, re.I)]
    for cat, pattern in PATTERNS.items():
        if cat in categories:
            spans += [(m.start(), m.end(), cat) for m in pattern.finditer(text)]
    for t in sorted(set(terms), key=len, reverse=True):
        spans += [(m.start(), m.end(), "term") for m in re.finditer(r"(?<!\w)" + re.escape(t) + r"(?!\w)", text, re.I)]
    spans.sort(key=lambda s: (s[0], -(s[1] - s[0])))
    pieces, counts, at = [], {}, 0
    for start, end, cat in spans:
        if start < at:
            continue  # overlaps an earlier, longer match
        if start > at:
            pieces.append({"text": text[at:start], "category": None})
        pieces.append({"text": text[start:end], "category": cat})
        counts[cat] = counts.get(cat, 0) + 1
        at = end
    if at < len(text):
        pieces.append({"text": text[at:], "category": None})
    redacted = "".join(p["text"] if p["category"] is None else f"[REDACTED {p['category'].upper()}]" for p in pieces)
    return {"pieces": pieces, "counts": [{"category": c, "label": CATEGORY_LABEL[c], "count": n} for c, n in sorted(counts.items())],
            "redacted_text": redacted}


def record_export(db: Session, user: AuthenticatedUser, inv: Investigation, counts: list[dict], request_id: Optional[str]) -> None:
    audit_service.record(db, action="investigation.briefing_export", actor_user_id=user.id, organization_id=inv.organization_id,
                         target_type="investigation", target_id=inv.id, request_id=request_id,
                         context_metadata={"redactions": {c["category"]: c["count"] for c in counts}})


# ---- comparison --------------------------------------------------------------------------------

def compare(db: Session, user: AuthenticatedUser, ids: list[str]) -> dict:
    if not 2 <= len(ids) <= 3:
        raise invalid("Compare two or three investigations.")
    invs = [investigation_service.get_accessible(db, user, i) for i in ids]
    healths = case_health_service.compute_many(db, invs)
    cases, sets = [], {"tags": [], "evidence": [], "records": [], "people": [], "requirements": []}
    for inv in invs:
        ev = _visible_evidence(db, user, inv)
        recs = [(r["record_type"], r["record_id"]) for r in links.effective_records(db, inv) if r["record_type"] != "evidence"]
        members = set(db.scalars(select(InvestigationMember.user_id).where(InvestigationMember.investigation_id == inv.id)))
        people = members | ({inv.assigned_user_id} if inv.assigned_user_id else set())
        reqs = requirements_service.for_investigation(db, user, inv)
        matrix = analysis_service.matrix(db, inv)
        leader = next((h["title"] for h in matrix["hypotheses"] if h["id"] == matrix["summary"]["least_inconsistent"]), None)
        h = healths[inv.id]
        cases.append({
            "id": inv.id, "title": inv.title, "status": inv.status, "priority": inv.priority, "due_date": inv.due_date,
            "created_at": inv.created_at, "assigned_user_id": inv.assigned_user_id, "tags": sorted(inv.tags or []),
            "health_score": h["score"], "health_grade": h["grade"], "idle_days": h["idle_days"],
            "evidence": [{"id": e.id, "title": e.title, "grade": analysis_service.grade_of(e)} for e in ev],
            "record_count": len(recs), "hypotheses": len(matrix["hypotheses"]), "leading_hypothesis": leader,
            "requirements": [{"id": r["id"], "code": r["code"]} for r in reqs], "people": sorted(people),
        })
        sets["tags"].append(set(inv.tags or []))
        sets["evidence"].append({e.id for e in ev})
        sets["records"].append(set(recs))
        sets["people"].append(people)
        sets["requirements"].append({r["id"] for r in reqs})
    names = _names(db, set().union(*sets["people"]))
    for c in cases:
        c["people"] = [{"id": p, "name": names.get(p, "Unknown")} for p in c["people"]]
        c["assignee_name"] = names.get(c["assigned_user_id"] or "")

    def common(key):
        return set.intersection(*sets[key]) if sets[key] else set()

    ev_titles = {e["id"]: e["title"] for c in cases for e in c["evidence"]}
    req_codes = {r["id"]: r["code"] for c in cases for r in c["requirements"]}
    shared = {
        "tags": sorted(common("tags")),
        "evidence": [{"id": e, "title": ev_titles[e]} for e in sorted(common("evidence"), key=lambda x: ev_titles[x])],
        "records": [{"record_type": t, "record_id": i} for t, i in sorted(common("records"))],
        "people": [{"id": p, "name": names.get(p, "Unknown")} for p in sorted(common("people"), key=lambda x: names.get(x, ""))],
        "requirements": [{"id": r, "code": req_codes[r]} for r in sorted(common("requirements"), key=lambda x: req_codes[x])],
    }
    return {"cases": cases, "shared": shared}
