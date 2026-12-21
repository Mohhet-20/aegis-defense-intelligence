"""Round 10 case features: case policy (default due dates, close rule), related investigations,
follow-up cases, pinned notes, task progress, CSV export and the due-date calendar."""
from __future__ import annotations

import csv
import io
from datetime import date, timedelta

from app.models.audit import AuditRecord

API = "/api/v1"


def _case(client, h, **body):
    r = client.post(f"{API}/investigations", json={"title": "Case", **body}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def _policy(client, h, **body):
    return client.put(f"{API}/organization/case-policy", json={"due_days": {}, "close_requires_tasks_done": False, **body}, headers=h)


# ---- case policy -------------------------------------------------------------------------------

def test_policy_defaults_are_off_and_readable_by_viewers(client, tokens, auth_header):
    r = client.get(f"{API}/organization/case-policy", headers=auth_header(tokens, "viewer"))
    assert r.json() == {"due_days": {"low": None, "normal": None, "high": None, "urgent": None}, "close_requires_tasks_done": False,
                        "close_requires_challenges_answered": False}
    assert _policy(client, auth_header(tokens, "analyst")).status_code == 403


def test_default_due_date_by_priority_applies_only_when_none_given(client, db, tokens, auth_header):
    admin = auth_header(tokens, "admin")
    r = _policy(client, admin, due_days={"urgent": 1, "high": 3})
    assert r.status_code == 200 and r.json()["due_days"] == {"low": None, "normal": None, "high": 3, "urgent": 1}
    assert db.query(AuditRecord).filter_by(action="org.case_policy_updated").count() == 1
    h = auth_header(tokens, "analyst")
    assert _case(client, h, priority="urgent")["due_date"] == (date.today() + timedelta(days=1)).isoformat()
    assert _case(client, h, priority="normal")["due_date"] is None
    assert _case(client, h, priority="high", due_date="2031-05-01")["due_date"] == "2031-05-01"
    assert _case(client, h, priority="high", due_date=None)["due_date"] is None  # explicitly none
    # A template's priority also picks up the default.
    assert _case(client, h, template="perimeter_intrusion")["due_date"] == (date.today() + timedelta(days=3)).isoformat()


def test_policy_validation(client, tokens, auth_header):
    admin = auth_header(tokens, "admin")
    assert _policy(client, admin, due_days={"extreme": 1}).status_code == 422
    assert _policy(client, admin, due_days={"high": 366}).status_code == 422
    assert _policy(client, admin, due_days={"high": -1}).status_code == 422


def test_open_tasks_block_closing_when_required(client, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    inv = _case(client, h)
    task = client.post(f"{API}/investigations/{inv['id']}/tasks", json={"title": "Check logs"}, headers=h).json()
    assert client.post(f"{API}/investigations/{inv['id']}/close", json={"reason": "done"}, headers=h).status_code == 200
    assert client.post(f"{API}/investigations/{inv['id']}/transition", json={"to_status": "open", "reason": "more"}, headers=h).status_code == 200
    _policy(client, auth_header(tokens, "admin"), close_requires_tasks_done=True)
    r = client.post(f"{API}/investigations/{inv['id']}/close", json={"reason": "done"}, headers=h)
    assert r.status_code == 409 and "1 open task" in r.json()["detail"]
    r = client.patch(f"{API}/investigations/{inv['id']}", json={"status": "closed", "closure_reason": "x"}, headers=h)
    assert r.status_code == 409
    client.patch(f"{API}/investigations/{inv['id']}/tasks/{task['id']}", json={"done": True}, headers=h)
    assert client.post(f"{API}/investigations/{inv['id']}/close", json={"reason": "done"}, headers=h).status_code == 200


# ---- related investigations --------------------------------------------------------------------

def test_relations_are_listed_on_both_sides_with_the_right_phrasing(client, db, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    a, b = _case(client, h, title="A"), _case(client, h, title="B")
    r = client.post(f"{API}/investigations/{a['id']}/relations", json={"to_investigation_id": b["id"], "kind": "duplicate", "note": "same alarm"}, headers=h)
    assert r.status_code == 201, r.text
    assert r.json()["label"] == "Duplicate of" and r.json()["other"]["title"] == "B" and r.json()["note"] == "same alarm"
    from_b = client.get(f"{API}/investigations/{b['id']}/relations", headers=h).json()
    assert from_b["hidden_count"] == 0 and [(i["label"], i["other"]["title"]) for i in from_b["items"]] == [("Has duplicate", "A")]
    # One link per pair, either way round; never to itself.
    assert client.post(f"{API}/investigations/{b['id']}/relations", json={"to_investigation_id": a["id"]}, headers=h).status_code == 409
    assert client.post(f"{API}/investigations/{a['id']}/relations", json={"to_investigation_id": a["id"]}, headers=h).status_code == 422
    assert client.post(f"{API}/investigations/{a['id']}/relations", json={"to_investigation_id": b["id"], "kind": "x"}, headers=h).status_code == 422
    rel_id = r.json()["id"]
    assert client.delete(f"{API}/investigations/{b['id']}/relations/{rel_id}", headers=h).status_code == 204  # removable from either side
    assert client.get(f"{API}/investigations/{a['id']}/relations", headers=h).json()["items"] == []
    actions = {x.action for x in db.query(AuditRecord).filter(AuditRecord.target_id.in_([a["id"], b["id"]]))}
    assert {"investigation.relation_add", "investigation.relation_remove"} <= actions


def test_links_to_cases_you_cannot_open_are_counted_not_named(client, tokens, auth_header, b_headers):
    admin, h = auth_header(tokens, "admin"), auth_header(tokens, "analyst")
    open_case = _case(client, h, title="Open")
    secret = _case(client, admin, title="Secret", is_restricted=True)
    assert client.post(f"{API}/investigations/{secret['id']}/relations", json={"to_investigation_id": open_case["id"]}, headers=admin).status_code == 201
    seen = client.get(f"{API}/investigations/{open_case['id']}/relations", headers=h).json()
    assert seen == {"items": [], "hidden_count": 1}
    # Linking to a case you cannot open, or another organization's, looks like a missing case.
    assert client.post(f"{API}/investigations/{open_case['id']}/relations", json={"to_investigation_id": secret["id"]}, headers=h).status_code == 404
    foreign = client.post(f"{API}/investigations", json={"title": "B"}, headers=b_headers).json()
    assert client.post(f"{API}/investigations/{open_case['id']}/relations", json={"to_investigation_id": foreign["id"]}, headers=h).status_code == 404
    assert client.post(f"{API}/investigations/{open_case['id']}/relations", json={"to_investigation_id": secret["id"]},
                       headers=auth_header(tokens, "viewer")).status_code == 403


# ---- follow-up cases ---------------------------------------------------------------------------

def test_follow_up_copies_the_case_and_its_open_tasks_and_links_back(client, db, tokens, auth_header, seeded_users):
    h = auth_header(tokens, "analyst")
    inv_user = seeded_users["investigator"]
    orig = _case(client, h, title="Gate 3", priority="high", tags=["gate"], purpose="Find out", is_restricted=True)
    client.post(f"{API}/investigations/{orig['id']}/members", json={"user_id": inv_user.id, "role": "reviewer"}, headers=h)
    t1 = client.post(f"{API}/investigations/{orig['id']}/tasks", json={"title": "Open one", "assignee_user_id": inv_user.id, "due_date": "2030-02-02"}, headers=h).json()
    t2 = client.post(f"{API}/investigations/{orig['id']}/tasks", json={"title": "Done one"}, headers=h).json()
    client.patch(f"{API}/investigations/{orig['id']}/tasks/{t2['id']}", json={"done": True}, headers=h)
    client.post(f"{API}/investigations/{orig['id']}/close", json={"reason": "handed over"}, headers=h)
    r = client.post(f"{API}/investigations/{orig['id']}/follow-up", json={}, headers=h)
    assert r.status_code == 201, r.text
    new = r.json()
    assert new["title"] == "Follow-up: Gate 3" and new["priority"] == "high" and new["tags"] == ["gate"]
    assert new["is_restricted"] and new["status"] == "open" and new["assigned_user_id"] == seeded_users["analyst"].id
    tasks = client.get(f"{API}/investigations/{new['id']}/tasks", headers=h).json()
    assert [(t["title"], t["assignee_user_id"], t["due_date"]) for t in tasks] == [("Open one", inv_user.id, "2030-02-02")]
    members = client.get(f"{API}/investigations/{new['id']}/members", headers=h).json()
    assert [(m["user_id"], m["role"]) for m in members] == [(inv_user.id, "reviewer")]
    rel = client.get(f"{API}/investigations/{new['id']}/relations", headers=h).json()["items"]
    assert [(i["label"], i["other"]["id"]) for i in rel] == [("Follow-up of", orig["id"])]
    back = client.get(f"{API}/investigations/{orig['id']}/relations", headers=h).json()["items"]
    assert [i["label"] for i in back] == ["Followed up by"]
    assert t1["id"] not in {t["id"] for t in tasks}  # copies, not moves
    r = client.post(f"{API}/investigations/{orig['id']}/follow-up", json={"title": "Next", "copy_open_tasks": False}, headers=h)
    assert r.json()["title"] == "Next" and client.get(f"{API}/investigations/{r.json()['id']}/tasks", headers=h).json() == []


def test_follow_up_keeps_the_original_owner_on_a_restricted_case(client, tokens, auth_header, seeded_users):
    admin = auth_header(tokens, "admin")
    orig = _case(client, admin, title="Secret", is_restricted=True, )
    client.patch(f"{API}/investigations/{orig['id']}", json={"assigned_user_id": seeded_users["investigator"].id}, headers=admin)
    new = client.post(f"{API}/investigations/{orig['id']}/follow-up", json={}, headers=admin).json()
    r = client.get(f"{API}/investigations/{new['id']}", headers=auth_header(tokens, "investigator"))
    assert r.status_code == 200


# ---- pinned notes ------------------------------------------------------------------------------

def test_pin_and_unpin_notes(client, db, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    inv = _case(client, h)
    notes = [client.post(f"{API}/investigations/{inv['id']}/notes", json={"body": f"n{i}", "note_kind": "observed_fact"}, headers=h).json() for i in range(6)]
    for n in notes[:5]:
        r = client.put(f"{API}/investigations/{inv['id']}/notes/{n['id']}/pin", headers=h)
        assert r.status_code == 200 and r.json()["pinned_at"] and r.json()["version"] == n["version"]
    assert client.put(f"{API}/investigations/{inv['id']}/notes/{notes[5]['id']}/pin", headers=h).status_code == 409
    assert client.put(f"{API}/investigations/{inv['id']}/notes/{notes[0]['id']}/pin", headers=h).status_code == 200  # already: no-op
    r = client.delete(f"{API}/investigations/{inv['id']}/notes/{notes[0]['id']}/pin", headers=h)
    assert r.json()["pinned_at"] is None
    assert client.put(f"{API}/investigations/{inv['id']}/notes/{notes[5]['id']}/pin", headers=h).status_code == 200
    listed = client.get(f"{API}/investigations/{inv['id']}/notes", headers=h).json()
    assert sum(1 for n in listed if n["pinned_at"]) == 5
    assert db.query(AuditRecord).filter_by(target_id=inv["id"], action="investigation.note_pin").count() == 6
    assert client.put(f"{API}/investigations/{inv['id']}/notes/{notes[1]['id']}/pin", headers=auth_header(tokens, "viewer")).status_code == 403


# ---- task progress, CSV export, calendar -------------------------------------------------------

def test_task_progress_only_for_visible_cases(client, tokens, auth_header):
    h, admin = auth_header(tokens, "analyst"), auth_header(tokens, "admin")
    a = _case(client, h)
    secret = _case(client, admin, is_restricted=True)
    for title in ("x", "y"):
        client.post(f"{API}/investigations/{a['id']}/tasks", json={"title": title}, headers=h)
    t = client.post(f"{API}/investigations/{a['id']}/tasks", json={"title": "z"}, headers=h).json()
    client.patch(f"{API}/investigations/{a['id']}/tasks/{t['id']}", json={"done": True}, headers=h)
    r = client.get(f"{API}/investigations/task-progress?ids={a['id']},{secret['id']},nope", headers=h)
    assert r.status_code == 200 and r.json() == {a["id"]: {"open": 2, "done": 1}}


def test_csv_export_uses_the_list_filters_and_neutralises_formulas(client, db, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    _case(client, h, title="=HYPERLINK(\"x\")", priority="urgent", tags=["a", "b"])
    _case(client, h, title="Quiet", priority="low")
    r = client.get(f"{API}/investigations/export.csv?priority=urgent", headers=h)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"] and r.headers["x-truncated"] == "false"
    rows = list(csv.reader(io.StringIO(r.text.lstrip("﻿"))))
    assert rows[0][:4] == ["id", "title", "status", "priority"]
    assert [row[1] for row in rows[1:]] == ["'=HYPERLINK(\"x\")"]
    assert rows[1][6] == "a;b"
    [audit] = db.query(AuditRecord).filter_by(action="investigation.list_export").all()
    assert audit.context_metadata["rows"] == 1 and audit.context_metadata["filters"]["priority"] == "urgent"
    assert client.get(f"{API}/investigations/export.csv", headers=auth_header(tokens, "viewer")).status_code == 403


def test_calendar_lists_open_cases_and_tasks_in_range(client, tokens, auth_header, seeded_users):
    h, admin = auth_header(tokens, "analyst"), auth_header(tokens, "admin")
    me = seeded_users["analyst"].id
    mine = _case(client, h, title="Mine", due_date="2030-03-10", assigned_user_id=me)
    _case(client, h, title="Other", due_date="2030-03-11")
    _case(client, h, title="Later", due_date="2030-05-01")
    closed = _case(client, h, title="Closed", due_date="2030-03-12")
    client.post(f"{API}/investigations/{closed['id']}/close", json={"reason": "x"}, headers=h)
    _case(client, admin, title="Secret", due_date="2030-03-13", is_restricted=True)
    client.post(f"{API}/investigations/{mine['id']}/tasks", json={"title": "Task for me", "due_date": "2030-03-10", "assignee_user_id": me}, headers=h)
    r = client.get(f"{API}/investigations/calendar?start=2030-03-01&end=2030-03-31", headers=h)
    assert r.status_code == 200
    assert [(i["type"], i["title"], i["due_date"]) for i in r.json()] == [
        ("investigation", "Mine", "2030-03-10"), ("task", "Task for me", "2030-03-10"), ("investigation", "Other", "2030-03-11")]
    r = client.get(f"{API}/investigations/calendar?start=2030-03-01&end=2030-03-31&mine=true", headers=h)
    assert [i["title"] for i in r.json()] == ["Mine", "Task for me"]
    assert client.get(f"{API}/investigations/calendar?start=2030-03-01&end=2030-05-31", headers=h).status_code == 422
    assert client.get(f"{API}/investigations/calendar?start=2030-03-02&end=2030-03-01", headers=h).status_code == 422
