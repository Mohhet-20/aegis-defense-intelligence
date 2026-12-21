"""Investigation due dates: set, change, clear, sort, audit, and overdue counting in My Work."""
from __future__ import annotations

from datetime import date, timedelta

from app.models.audit import AuditRecord as AuditLog

API = "/api/v1"


def _create(client, h, **extra):
    r = client.post(f"{API}/investigations", json={"title": "Due case", **extra}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_set_change_and_clear(client, db, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    inv = _create(client, h, due_date="2027-01-15")
    assert inv["due_date"] == "2027-01-15"
    r = client.patch(f"{API}/investigations/{inv['id']}", json={"priority": "high"}, headers=h)
    assert r.json()["due_date"] == "2027-01-15", "leaving it out keeps it"
    r = client.patch(f"{API}/investigations/{inv['id']}", json={"due_date": "2027-02-01"}, headers=h)
    assert r.json()["due_date"] == "2027-02-01"
    r = client.patch(f"{API}/investigations/{inv['id']}", json={"due_date": None}, headers=h)
    assert r.status_code == 200 and r.json()["due_date"] is None

    audits = db.query(AuditLog).filter_by(action="investigation.update", target_id=inv["id"]).order_by(AuditLog.chain_seq).all()
    assert [a.context_metadata.get("due_date", "absent") for a in audits] == ["absent", "2027-02-01", None]


def test_implausible_dates_are_refused(client, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    for bad in ("1999-12-31", "2101-01-01", "next week"):
        assert client.post(f"{API}/investigations", json={"title": "x", "due_date": bad}, headers=h).status_code == 422, bad


def test_sort_by_due_date_puts_undated_last(client, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    tag = "duesort"
    late = _create(client, h, due_date="2027-03-01", tags=[tag])["id"]
    none = _create(client, h, tags=[tag])["id"]
    soon = _create(client, h, due_date="2027-01-01", tags=[tag])["id"]
    for direction, expected in (("asc", [soon, late, none]), ("desc", [late, soon, none])):
        r = client.get(f"{API}/investigations?tag={tag}&sort_by=due_date&sort_dir={direction}", headers=h)
        assert [i["id"] for i in r.json()["items"]] == expected, direction


def test_my_work_counts_overdue_assigned_cases(client, seeded_users, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    me = seeded_users["investigator"].id
    today = date.today()
    overdue = _create(client, h, assigned_user_id=me, due_date=str(today - timedelta(days=3)))["id"]
    _create(client, h, assigned_user_id=me, due_date=str(today + timedelta(days=30)))
    _create(client, h, assigned_user_id=me)
    closed = _create(client, h, assigned_user_id=me, due_date=str(today - timedelta(days=9)), initial_status="open")["id"]
    assert client.post(f"{API}/investigations/{closed}/close", json={"reason": "done"}, headers=h).status_code == 200

    work = client.get(f"{API}/investigations/my-work", headers=auth_header(tokens, "investigator")).json()
    assert work["overdue_total"] == 1, "a closed case is not overdue"
    assert work["assigned"][0]["id"] == overdue, "same priority: earliest due date first"
    assert [i["due_date"] is None for i in work["assigned"]] == [False, False, True]
