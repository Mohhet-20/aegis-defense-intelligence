"""GET /investigations/my-work: assigned cases in progress, cases waiting for my review, and open
review questions assigned to me, limited to what I can open now."""
from __future__ import annotations

API = "/api/v1"


def _inv(client, h, **body):
    r = client.post(f"{API}/investigations", json={"title": "Case", **body}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _move(client, h, inv, *statuses):
    for st in statuses:
        r = client.post(f"{API}/investigations/{inv}/transition", json={"to_status": st, "reason": "test"}, headers=h)
        assert r.status_code == 200, r.text


def test_empty_for_someone_with_nothing_waiting(client, seeded_users, tokens, auth_header):
    r = client.get(f"{API}/investigations/my-work", headers=auth_header(tokens, "viewer"))
    assert r.status_code == 200
    assert r.json() == {"assigned": [], "assigned_total": 0, "to_review": [], "to_review_total": 0,
                        "questions": [], "questions_total": 0, "following": [], "following_total": 0, "overdue_total": 0,
                        "tasks": [], "tasks_total": 0}


def test_assigned_in_progress_sorted_by_priority(client, seeded_users, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    me = seeded_users["investigator"].id
    low = _inv(client, h, title="Low one", priority="low", assigned_user_id=me)
    urgent = _inv(client, h, title="Urgent one", priority="urgent", assigned_user_id=me)
    _inv(client, h, title="Someone else's", assigned_user_id=seeded_users["admin"].id)
    closed = _inv(client, h, title="Closed one", assigned_user_id=me)
    r = client.post(f"{API}/investigations/{closed}/close", json={"reason": "done"}, headers=h)
    assert r.status_code == 200, r.text

    body = client.get(f"{API}/investigations/my-work", headers=auth_header(tokens, "investigator")).json()
    assert [i["id"] for i in body["assigned"]] == [urgent, low]
    assert body["assigned_total"] == 2
    assert set(body["assigned"][0]) == {"id", "title", "status", "priority", "is_restricted", "updated_at", "due_date"}


def test_review_queue_lists_pending_review_cases_where_i_am_reviewer(client, seeded_users, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    me = seeded_users["investigator"].id
    waiting = _inv(client, h, title="Ready for review")
    not_yet = _inv(client, h, title="Still active")
    for inv in (waiting, not_yet):
        assert client.post(f"{API}/investigations/{inv}/members", json={"user_id": me, "role": "reviewer"}, headers=h).status_code == 201
    _move(client, h, waiting, "active", "pending_review")
    as_member = _inv(client, h, title="Plain member")
    client.post(f"{API}/investigations/{as_member}/members", json={"user_id": me}, headers=h)
    _move(client, h, as_member, "active", "pending_review")

    body = client.get(f"{API}/investigations/my-work", headers=auth_header(tokens, "investigator")).json()
    assert [i["title"] for i in body["to_review"]] == ["Ready for review"]


def test_open_questions_assigned_to_me_only_where_i_have_access(client, seeded_users, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    me = seeded_users["investigator"].id
    open_case = _inv(client, h, title="Open case")
    secret = _inv(client, h, title="Restricted case", is_restricted=True)
    for inv, text in ((open_case, "Is the van the same one?"), (secret, "Hidden question")):
        r = client.post(f"{API}/investigations/{inv}/notes",
                        json={"body": text, "note_kind": "review_question", "assignee_user_id": me}, headers=h)
        assert r.status_code == 201, r.text
    resolved = client.post(f"{API}/investigations/{open_case}/notes",
                           json={"body": "Already answered", "note_kind": "review_question", "assignee_user_id": me}, headers=h).json()
    client.patch(f"{API}/investigations/{open_case}/notes/{resolved['id']}",
                 json={"expected_version": 1, "resolution_status": "resolved"}, headers=h)

    body = client.get(f"{API}/investigations/my-work", headers=auth_header(tokens, "investigator")).json()
    assert [(q["investigation_title"], q["body"]) for q in body["questions"]] == [("Open case", "Is the van the same one?")]
    assert body["questions"][0]["author_name"] == seeded_users["analyst"].display_name
    assert body["questions_total"] == 1
    assert "Hidden question" not in str(body) and "Restricted case" not in str(body)

    assert client.post(f"{API}/investigations/{secret}/members", json={"user_id": me}, headers=h).status_code == 201
    body = client.get(f"{API}/investigations/my-work", headers=auth_header(tokens, "investigator")).json()
    assert body["questions_total"] == 2


def test_other_organizations_work_never_appears(client, seeded_users, tokens, auth_header, b_headers):
    _inv(client, b_headers, title="Org B case")
    body = client.get(f"{API}/investigations/my-work", headers=b_headers).json()
    assert body["assigned"] == []
    r = client.get(f"{API}/investigations/my-work", headers=auth_header(tokens, "admin")).json()
    assert all(i["title"] != "Org B case" for i in r["assigned"])
