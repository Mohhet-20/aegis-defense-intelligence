"""Batch 2: decision log, handover briefs (with acknowledgement), case health, the stale-case radar
and the workload view."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.models.audit import AuditRecord
from app.models.investigation import Investigation
from app.models.investigation_workspace import InvestigationNote
from app.models.watchlist import Notification

API = "/api/v1"


def _case(client, h, **body):
    r = client.post(f"{API}/investigations", json={"title": "Case", **body}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def _age(db, cid, days):
    """Make a case look idle for `days`: its update time, audit records and notes move back."""
    past = datetime.now(timezone.utc) - timedelta(days=days)
    inv = db.get(Investigation, cid)
    inv.updated_at = past
    inv.created_at = past
    db.query(AuditRecord).filter(AuditRecord.target_id == cid).update({"created_at": past}, synchronize_session=False)
    db.query(InvestigationNote).filter(InvestigationNote.investigation_id == cid).update({"created_at": past}, synchronize_session=False)
    db.commit()


# ---- decision log ------------------------------------------------------------------------------

def test_decisions_are_append_only_superseded_and_reversed(client, db, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    cid = _case(client, h)["id"]
    base = f"{API}/investigations/{cid}/decisions"
    a = client.post(base, json={"title": "Scope", "decision": "Limit to gate 3", "rationale": "Only gate with a badge log",
                                "alternatives": "All gates"}, headers=h)
    assert a.status_code == 201, a.text
    a = a.json()
    b = client.post(base, json={"title": "Scope", "decision": "Gates 3 and 4", "supersedes_id": a["id"]}, headers=h).json()
    assert b["supersedes_id"] == a["id"]
    items = client.get(base, headers=auth_header(tokens, "viewer")).json()
    assert [d["id"] for d in items] == [b["id"], a["id"]]
    assert items[1]["status"] == "superseded" and items[1]["superseded_by_id"] == b["id"]
    # superseded decisions cannot be superseded or reversed again
    assert client.post(base, json={"title": "x", "decision": "y", "supersedes_id": a["id"]}, headers=h).status_code == 409
    assert client.post(f"{base}/{a['id']}/reverse", json={"reason": "r"}, headers=h).status_code == 409
    assert client.post(f"{base}/{b['id']}/reverse", json={"reason": ""}, headers=h).status_code == 422
    r = client.post(f"{base}/{b['id']}/reverse", json={"reason": "Gate 4 log was corrupted"}, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "reversed" and r.json()["reversed_at"]
    assert client.post(base, json={"title": "x", "decision": "y"}, headers=auth_header(tokens, "viewer")).status_code == 403
    assert db.query(AuditRecord).filter(AuditRecord.action.in_(["investigation.decision_record", "investigation.decision_reverse"])).count() == 3


def test_decisions_on_archived_cases_are_read_only(client, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    cid = _case(client, h)["id"]
    client.post(f"{API}/investigations/{cid}/close", json={"reason": "done"}, headers=h)
    client.post(f"{API}/investigations/{cid}/archive", json={}, headers=h)
    assert client.post(f"{API}/investigations/{cid}/decisions", json={"title": "x", "decision": "y"}, headers=h).status_code == 409


# ---- handovers ---------------------------------------------------------------------------------

def test_handover_reassigns_snapshots_notifies_and_is_acknowledged(client, db, tokens, auth_header, seeded_users):
    analyst, inv_h = auth_header(tokens, "analyst"), auth_header(tokens, "investigator")
    me, them = seeded_users["analyst"], seeded_users["investigator"]
    cid = _case(client, analyst, assigned_user_id=me.id, priority="high")["id"]
    client.post(f"{API}/investigations/{cid}/tasks", json={"title": "Pull CCTV"}, headers=analyst)
    base = f"{API}/investigations/{cid}/handovers"
    r = client.post(base, json={"to_user_id": them.id, "summary": "Insider is the lead.", "next_steps": "Interview guard",
                                "risks": "Logs rotate Friday"}, headers=analyst)
    assert r.status_code == 201, r.text
    hov = r.json()
    assert hov["status"] == "pending" and hov["reassigned"] is True
    assert hov["snapshot"]["open_tasks"] == 1 and hov["snapshot"]["priority"] == "high"
    assert client.get(f"{API}/investigations/{cid}", headers=analyst).json()["assigned_user_id"] == them.id
    assert db.query(Notification).filter_by(user_id=them.id, kind="investigation_handover").count() == 1
    pending = client.get(f"{API}/handovers/pending", headers=inv_h).json()
    assert [p["id"] for p in pending] == [hov["id"]] and pending[0]["from_name"]
    assert client.get(f"{API}/handovers/pending", headers=analyst).json() == []
    # one pending handover at a time
    assert client.post(base, json={"to_user_id": seeded_users["admin"].id, "summary": "x"}, headers=analyst).status_code == 409
    # only the recipient acknowledges
    assert client.post(f"{base}/{hov['id']}/acknowledge", json={}, headers=analyst).status_code == 403
    r = client.post(f"{base}/{hov['id']}/acknowledge", json={"note": "Got it"}, headers=inv_h)
    assert r.status_code == 200 and r.json()["status"] == "acknowledged" and r.json()["ack_note"] == "Got it"
    assert db.query(Notification).filter_by(user_id=me.id, kind="investigation_handover").count() == 1
    assert client.get(f"{API}/handovers/pending", headers=inv_h).json() == []
    assert client.post(f"{base}/{hov['id']}/cancel", headers=analyst).status_code == 409


def test_handover_validation_and_cancel(client, tokens, auth_header, seeded_users):
    analyst = auth_header(tokens, "analyst")
    cid = _case(client, analyst)["id"]
    base = f"{API}/investigations/{cid}/handovers"
    assert client.post(base, json={"to_user_id": seeded_users["analyst"].id, "summary": "x"}, headers=analyst).status_code == 422
    assert client.post(base, json={"to_user_id": seeded_users["viewer"].id, "summary": "x"}, headers=analyst).status_code == 422
    assert client.post(base, json={"to_user_id": "nobody", "summary": "x"}, headers=analyst).status_code == 422
    h = client.post(base, json={"to_user_id": seeded_users["investigator"].id, "summary": "x", "reassign": False}, headers=analyst).json()
    assert client.get(f"{API}/investigations/{cid}", headers=analyst).json()["assigned_user_id"] is None
    assert client.post(f"{base}/{h['id']}/cancel", headers=auth_header(tokens, "investigator")).status_code == 403
    assert client.post(f"{base}/{h['id']}/cancel", headers=analyst).json()["status"] == "cancelled"
    assert client.get(f"{API}/handovers/pending", headers=auth_header(tokens, "investigator")).json() == []


def test_handover_to_someone_who_cannot_open_a_restricted_case_is_refused(client, tokens, auth_header, seeded_users):
    analyst = auth_header(tokens, "analyst")
    cid = _case(client, analyst, is_restricted=True, assigned_user_id=seeded_users["analyst"].id)["id"]
    r = client.post(f"{API}/investigations/{cid}/handovers", json={"to_user_id": seeded_users["investigator"].id, "summary": "x"}, headers=analyst)
    assert r.status_code == 422 and "member" in r.json()["detail"]


# ---- health ------------------------------------------------------------------------------------

def test_health_starts_at_100_and_explains_each_deduction(client, db, tokens, auth_header, seeded_users):
    h = auth_header(tokens, "analyst")
    fresh = _case(client, h, assigned_user_id=seeded_users["analyst"].id)["id"]
    r = client.get(f"{API}/investigations/{fresh}/health", headers=auth_header(tokens, "viewer")).json()
    assert r["score"] == 100 and r["grade"] == "healthy" and r["factors"] == [] and r["idle_days"] == 0

    sick = _case(client, h, due_date=(datetime.now(timezone.utc).date() - timedelta(days=3)).isoformat())["id"]
    client.post(f"{API}/investigations/{sick}/assumptions", json={"statement": "Clock is right"}, headers=h)
    client.post(f"{API}/investigations/{sick}/challenges", json={"body": "Why?"}, headers=auth_header(tokens, "investigator"))
    _age(db, sick, 20)
    r = client.get(f"{API}/investigations/{sick}/health", headers=h).json()
    keys = {f["key"]: f["impact"] for f in r["factors"]}
    assert keys == {"overdue": -25, "no_owner": -15, "idle": -15, "open_challenges": -10, "weak_assumptions": -5, "no_evidence": -10}
    assert r["score"] == 20 and r["grade"] == "at_risk" and r["idle_days"] == 20
    assert all(f["tab"] in ("overview", "analysis", "notes", "evidence") for f in r["factors"])

    client.post(f"{API}/investigations/{fresh}/close", json={"reason": "done"}, headers=h)
    closed = client.get(f"{API}/investigations/{fresh}/health", headers=h).json()
    assert closed["score"] is None and closed["grade"] is None


# ---- stale radar and workload ------------------------------------------------------------------

def test_stale_radar_lists_idle_visible_cases_longest_first(client, db, tokens, auth_header, seeded_users):
    h = auth_header(tokens, "analyst")
    a = _case(client, h, title="Old", assigned_user_id=seeded_users["analyst"].id)["id"]
    b = _case(client, h, title="Older", priority="urgent")["id"]
    _case(client, h, title="Fresh")
    secret = _case(client, auth_header(tokens, "admin"), title="Secret", is_restricted=True)["id"]
    _age(db, a, 20)
    _age(db, b, 65)
    _age(db, secret, 90)
    r = client.get(f"{API}/investigations/stale", headers=h).json()
    assert [i["title"] for i in r["items"]] == ["Older", "Old"]
    assert r["buckets"] == {"14_29": 1, "30_59": 0, "60_plus": 1}
    assert r["items"][1]["assignee_name"] and r["items"][0]["idle_days"] == 65
    assert [i["title"] for i in client.get(f"{API}/investigations/stale?mine=true", headers=h).json()["items"]] == ["Old"]
    assert client.get(f"{API}/investigations/stale?days=30", headers=h).json()["total"] == 1
    # a note brings a case back to life
    client.post(f"{API}/investigations/{a}/notes", json={"body": "Still on it"}, headers=h)
    assert [i["title"] for i in client.get(f"{API}/investigations/stale", headers=h).json()["items"]] == ["Older"]
    assert client.get(f"{API}/investigations/stale?days=0", headers=h).status_code == 422


def test_workload_counts_per_person_over_visible_cases(client, db, tokens, auth_header, seeded_users):
    h = auth_header(tokens, "analyst")
    me, them = seeded_users["analyst"], seeded_users["investigator"]
    c1 = _case(client, h, assigned_user_id=me.id, priority="urgent", due_date=(datetime.now(timezone.utc).date() - timedelta(days=1)).isoformat())["id"]
    _case(client, h, assigned_user_id=me.id, priority="low", due_date=(datetime.now(timezone.utc).date() + timedelta(days=3)).isoformat())
    _case(client, h, priority="high")
    client.post(f"{API}/investigations/{c1}/tasks", json={"title": "t", "assignee_user_id": them.id,
                                                          "due_date": (datetime.now(timezone.utc).date() - timedelta(days=2)).isoformat()}, headers=h)
    r = client.get(f"{API}/investigations/workload", headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    rows = {p["user_id"]: p for p in body["people"]}
    assert rows[me.id]["open_cases"] == 2 and rows[me.id]["by_priority"]["urgent"] == 1
    assert rows[me.id]["overdue_cases"] == 1 and rows[me.id]["due_this_week"] == 1
    assert rows[them.id]["open_tasks"] == 1 and rows[them.id]["overdue_tasks"] == 1
    assert seeded_users["viewer"].id not in rows
    assert body["unassigned"]["open_cases"] == 1 and body["unassigned"]["by_priority"]["high"] == 1
    assert body["people"][0]["user_id"] == me.id
    assert client.get(f"{API}/investigations/workload", headers=auth_header(tokens, "viewer")).status_code == 403
