"""Bulk actions on the investigations list: each case checked and audited on its own."""
from __future__ import annotations

from app.models.audit import AuditRecord
from app.models.watchlist import Notification

API = "/api/v1"


def _case(client, h, **body):
    r = client.post(f"{API}/investigations", json={"title": "Case", **body}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def _bulk(client, h, **body):
    return client.post(f"{API}/investigations/bulk-update", json=body, headers=h)


def test_sets_priority_due_date_and_tags_on_several_cases(client, db, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    a = _case(client, h, tags=["night"])
    b = _case(client, h, priority="high", tags=["old"])
    r = _bulk(client, h, investigation_ids=[a["id"], b["id"]], priority="high", due_date="2030-01-31",
              add_tags=["Harbour", "night"], remove_tags=["old"])
    assert r.status_code == 200, r.text
    assert r.json() == {"updated": [a["id"], b["id"]], "unchanged": [], "skipped": []}
    ga = client.get(f"{API}/investigations/{a['id']}", headers=h).json()
    gb = client.get(f"{API}/investigations/{b['id']}", headers=h).json()
    assert ga["priority"] == "high" and ga["due_date"] == "2030-01-31" and ga["tags"] == ["night", "harbour"]
    assert gb["tags"] == ["harbour", "night"]
    audits = db.query(AuditRecord).filter_by(action="investigation.update", target_id=b["id"]).all()
    [audit] = [x for x in audits if (x.context_metadata or {}).get("bulk")]
    assert "priority" not in audit.context_metadata["changes"]  # it was already high
    assert audit.context_metadata["changes"]["tags"] == {"before": ["old"], "after": ["harbour", "night"]}


def test_nothing_changed_is_reported_as_unchanged_without_audit(client, db, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    a = _case(client, h, priority="low")
    r = _bulk(client, h, investigation_ids=[a["id"]], priority="low", remove_tags=["absent"])
    assert r.json() == {"updated": [], "unchanged": [a["id"]], "skipped": []}
    assert not [x for x in db.query(AuditRecord).filter_by(target_id=a["id"], action="investigation.update").all()]


def test_assigning_notifies_and_clearing_works(client, db, tokens, auth_header, seeded_users):
    h = auth_header(tokens, "analyst")
    a, b = _case(client, h), _case(client, h)
    inv_user = seeded_users["investigator"]
    r = _bulk(client, h, investigation_ids=[a["id"], b["id"]], assigned_user_id=inv_user.id)
    assert r.json()["updated"] == [a["id"], b["id"]]
    notes = db.query(Notification).filter_by(user_id=inv_user.id, kind="investigation_assigned").all()
    assert len(notes) == 2
    r = _bulk(client, h, investigation_ids=[a["id"]], assigned_user_id=None, due_date=None)
    assert r.json()["updated"] == [a["id"]]
    assert client.get(f"{API}/investigations/{a['id']}", headers=h).json()["assigned_user_id"] is None


def test_invisible_missing_and_archived_cases_are_skipped(client, tokens, auth_header, seeded_users, b_headers):
    admin = auth_header(tokens, "admin")
    h = auth_header(tokens, "analyst")
    secret = _case(client, admin, is_restricted=True)
    archived = _case(client, h)
    assert client.post(f"{API}/investigations/{archived['id']}/close", json={"reason": "done"}, headers=h).status_code in (200, 201)
    assert client.post(f"{API}/investigations/{archived['id']}/archive", json={}, headers=h).status_code in (200, 201)
    foreign = client.post(f"{API}/investigations", json={"title": "B"}, headers=b_headers).json()
    ok = _case(client, h)
    r = _bulk(client, h, investigation_ids=[secret["id"], archived["id"], foreign["id"], "nope", ok["id"], ok["id"]],
              priority="urgent")
    assert r.status_code == 200
    assert r.json()["updated"] == [ok["id"]]
    assert r.json()["skipped"] == [
        {"id": secret["id"], "reason": "not_found"}, {"id": archived["id"], "reason": "archived"},
        {"id": foreign["id"], "reason": "not_found"}, {"id": "nope", "reason": "not_found"},
    ]
    assert client.get(f"{API}/investigations/{secret['id']}", headers=admin).json()["priority"] == "normal"


def test_tag_limit_skips_the_case(client, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    full = _case(client, h, tags=[f"t{i}" for i in range(19)])
    r = _bulk(client, h, investigation_ids=[full["id"]], add_tags=["a", "b"])
    assert r.json()["skipped"] == [{"id": full["id"], "reason": "too_many_tags"}]


def test_validation(client, tokens, auth_header, b_headers):
    h = auth_header(tokens, "analyst")
    a = _case(client, h)
    assert _bulk(client, h, investigation_ids=[a["id"]]).status_code == 422  # nothing to change
    assert _bulk(client, h, investigation_ids=[], priority="high").status_code == 422
    assert _bulk(client, h, investigation_ids=[a["id"]], priority="extreme").status_code == 422
    assert _bulk(client, h, investigation_ids=[a["id"]], priority=None).status_code == 422
    assert _bulk(client, h, investigation_ids=[a["id"]], add_tags=["x"], remove_tags=["X"]).status_code == 422
    assert _bulk(client, h, investigation_ids=[f"i{n}" for n in range(101)], priority="high").status_code == 422
    badmin_id = client.get(f"{API}/auth/me", headers=b_headers).json()["id"]
    assert _bulk(client, h, investigation_ids=[a["id"]], assigned_user_id=badmin_id).status_code == 422
    assert _bulk(client, auth_header(tokens, "viewer"), investigation_ids=[a["id"]], priority="high").status_code == 403
