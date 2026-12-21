"""Investigation tasks: CRUD, ordering, assignment notices, access rules, archive lock, audit, My Work."""
from __future__ import annotations

from app.models.audit import AuditRecord
from app.models.watchlist import Notification

API = "/api/v1"


def _inv(client, h, **extra):
    r = client.post(f"{API}/investigations", json={"title": "Dock 4 survey", "initial_status": "open", **extra}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _task(client, h, inv, **body):
    r = client.post(f"{API}/investigations/{inv}/tasks", json={"title": "Pull gate logs", **body}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def _notices(db, user):
    db.expire_all()
    return db.query(Notification).filter_by(user_id=user.id, kind="investigation_task").order_by(Notification.created_at).all()


def test_create_list_order_and_tick_off(client, db, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    inv = _inv(client, h)
    undated = _task(client, h, inv, title="  Interview   the night guard ")
    late = _task(client, h, inv, title="Check CCTV", due_date="2027-02-01")
    soon = _task(client, h, inv, title="Pull gate logs", due_date="2027-01-10")
    assert undated["title"] == "Interview the night guard"
    ids = [t["id"] for t in client.get(f"{API}/investigations/{inv}/tasks", headers=h).json()]
    assert ids == [soon["id"], late["id"], undated["id"]], "open first, earliest due first, undated last"

    r = client.patch(f"{API}/investigations/{inv}/tasks/{soon['id']}", json={"done": True}, headers=h)
    assert r.status_code == 200 and r.json()["done_at"] and r.json()["done_by_user_id"]
    ids = [t["id"] for t in client.get(f"{API}/investigations/{inv}/tasks", headers=h).json()]
    assert ids[-1] == soon["id"], "done tasks go last"
    r = client.patch(f"{API}/investigations/{inv}/tasks/{soon['id']}", json={"done": False}, headers=h)
    assert r.json()["done_at"] is None

    r = client.patch(f"{API}/investigations/{inv}/tasks/{late['id']}", json={"due_date": None, "title": "Check CCTV 2-4"}, headers=h)
    assert r.json()["due_date"] is None and r.json()["title"] == "Check CCTV 2-4"
    assert client.delete(f"{API}/investigations/{inv}/tasks/{late['id']}", headers=h).status_code == 204
    assert len(client.get(f"{API}/investigations/{inv}/tasks", headers=h).json()) == 2

    actions = [a.action for a in db.query(AuditRecord).filter_by(target_id=inv).order_by(AuditRecord.chain_seq)
               if a.action.startswith("investigation.task_")]
    assert actions == ["investigation.task_create"] * 3 + ["investigation.task_update"] * 3 + ["investigation.task_delete"]


def test_assignee_is_notified_and_sees_it_in_my_work(client, db, seeded_users, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    inv = _inv(client, h)
    task = _task(client, h, inv, assignee_user_id=seeded_users["investigator"].id, due_date="2027-01-05")
    [n] = _notices(db, seeded_users["investigator"])
    assert n.title == f"{seeded_users['analyst'].display_name} gave you a task in “Dock 4 survey”"
    assert n.body == "Pull gate logs Due 2027-01-05."

    work = client.get(f"{API}/investigations/my-work", headers=auth_header(tokens, "investigator")).json()
    assert [t["task_id"] for t in work["tasks"]] == [task["id"]] and work["tasks_total"] == 1
    assert work["tasks"][0]["investigation_title"] == "Dock 4 survey"

    # reassigning tells the new person; ticking it off removes it from My Work
    client.patch(f"{API}/investigations/{inv}/tasks/{task['id']}", json={"assignee_user_id": seeded_users["viewer"].id}, headers=h)
    assert len(_notices(db, seeded_users["viewer"])) == 1
    client.patch(f"{API}/investigations/{inv}/tasks/{task['id']}", json={"done": True}, headers=h)
    assert client.get(f"{API}/investigations/my-work", headers=auth_header(tokens, "viewer")).json()["tasks_total"] == 0


def test_assignee_must_be_able_to_open_the_case(client, seeded_users, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    inv = _inv(client, h, is_restricted=True)
    r = client.post(f"{API}/investigations/{inv}/tasks", json={"title": "x", "assignee_user_id": seeded_users["viewer"].id}, headers=h)
    assert r.status_code == 422 and "add them as a member" in r.text
    r = client.post(f"{API}/investigations/{inv}/tasks", json={"title": "x", "assignee_user_id": "nobody"}, headers=h)
    assert r.status_code == 422


def test_viewers_read_but_cannot_change_and_outsiders_cannot_see(client, seeded_users, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    inv = _inv(client, h)
    task = _task(client, h, inv)
    viewer = auth_header(tokens, "viewer")
    assert client.get(f"{API}/investigations/{inv}/tasks", headers=viewer).status_code == 200
    assert client.post(f"{API}/investigations/{inv}/tasks", json={"title": "x"}, headers=viewer).status_code == 403
    assert client.patch(f"{API}/investigations/{inv}/tasks/{task['id']}", json={"done": True}, headers=viewer).status_code == 403

    restricted = _inv(client, h, is_restricted=True)
    assert client.get(f"{API}/investigations/{restricted}/tasks", headers=auth_header(tokens, "investigator")).status_code == 404
    other = _inv(client, h)
    assert client.patch(f"{API}/investigations/{other}/tasks/{task['id']}", json={"done": True}, headers=h).status_code == 404


def test_archived_case_tasks_are_read_only(client, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    inv = _inv(client, h)
    task = _task(client, h, inv)
    client.post(f"{API}/investigations/{inv}/close", json={"reason": "done"}, headers=h)
    assert client.post(f"{API}/investigations/{inv}/archive", json={"reason": "keep"}, headers=h).status_code == 200
    assert client.patch(f"{API}/investigations/{inv}/tasks/{task['id']}", json={"done": True}, headers=h).status_code == 409
    assert client.post(f"{API}/investigations/{inv}/tasks", json={"title": "late"}, headers=h).status_code == 409
    assert client.get(f"{API}/investigations/{inv}/tasks", headers=h).status_code == 200


def test_task_due_date_range(client, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    inv = _inv(client, h)
    r = client.post(f"{API}/investigations/{inv}/tasks", json={"title": "x", "due_date": "1900-01-01"}, headers=h)
    assert r.status_code == 422
