"""Investigation templates: listing, creating from one (defaults, merged tags, starter tasks), validation."""
from __future__ import annotations

from app.models.audit import AuditRecord
from app.services.investigation_templates import BY_KEY

API = "/api/v1"


def test_templates_are_listed_for_readers(client, tokens, auth_header):
    r = client.get(f"{API}/investigations/templates", headers=auth_header(tokens, "viewer"))
    assert r.status_code == 200
    keys = [t["key"] for t in r.json()]
    assert keys == list(BY_KEY) and "perimeter_intrusion" in keys
    assert all(t["tasks"] and t["purpose"] and t["name"] for t in r.json())


def test_create_from_template_fills_gaps_and_adds_tasks(client, db, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    t = BY_KEY["perimeter_intrusion"]
    r = client.post(f"{API}/investigations", json={"title": "North fence alarm", "template": t.key, "tags": ["night", "perimeter"]},
                    headers=h)
    assert r.status_code == 201, r.text
    inv = r.json()
    assert inv["priority"] == t.priority and inv["purpose"] == t.purpose
    assert inv["tags"] == ["perimeter", "intrusion", "night"]
    tasks = client.get(f"{API}/investigations/{inv['id']}/tasks", headers=h).json()
    assert [x["title"] for x in tasks] == list(t.tasks)
    assert all(x["assignee_user_id"] is None and x["due_date"] is None for x in tasks)
    [audit] = db.query(AuditRecord).filter_by(target_id=inv["id"], action="investigation.tasks_from_template").all()
    assert audit.context_metadata["template"] == t.key


def test_explicit_values_win_over_the_template(client, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    r = client.post(f"{API}/investigations", json={"title": "Minor", "template": "perimeter_intrusion", "priority": "low",
                                                   "purpose": "Just checking"}, headers=h)
    assert r.json()["priority"] == "low" and r.json()["purpose"] == "Just checking"


def test_unknown_template_is_refused(client, tokens, auth_header):
    r = client.post(f"{API}/investigations", json={"title": "x", "template": "nope"}, headers=auth_header(tokens, "analyst"))
    assert r.status_code == 422


def test_without_a_template_no_tasks_are_added(client, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    inv = client.post(f"{API}/investigations", json={"title": "Plain"}, headers=h).json()
    assert client.get(f"{API}/investigations/{inv['id']}/tasks", headers=h).json() == []
