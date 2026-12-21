"""Collaboration notices: @mentions in investigation notes, review questions assigned to someone,
investigation assignment and membership. Only people who can open the investigation are told."""
from __future__ import annotations

import pytest

from app.models.user import User
from app.models.watchlist import Notification
from app.services.collaboration_notice_service import mentioned_usernames

API = "/api/v1"


def _notices(db, user, prefix="investigation_"):
    db.expire_all()
    return [n for n in db.query(Notification).filter_by(user_id=user.id).order_by(Notification.created_at)
            if n.kind.startswith(prefix)]


def _investigation(client, headers, **extra):
    r = client.post(f"{API}/investigations", json={"title": "Harbour gate", **extra}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _note(client, headers, inv, body, **extra):
    r = client.post(f"{API}/investigations/{inv}/notes", json={"body": body, **extra}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


@pytest.mark.parametrize("text,expected", [
    ("@analyst please check", ["analyst"]),
    ("cc @Viewer, @analyst and @VIEWER.", ["viewer", "analyst"]),
    ("mail analyst@example.org or user.@x", []),
    ("thanks @investigator.", ["investigator"]),
    ("@a is too short; @jo.doe-2 works", ["jo.doe-2"]),
    ("", []),
])
def test_mention_parsing(text, expected):
    assert mentioned_usernames(text) == expected


def test_mentions_are_capped():
    assert len(mentioned_usernames(" ".join(f"@user{i}" for i in range(40)))) == 20


def test_mention_notifies_readers_but_not_the_author(client, db, seeded_users, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    inv = _investigation(client, h)
    _note(client, h, inv, "Gate logs disagree with the camera. @investigator @viewer can you look? @analyst @nobody")

    for name in ("investigator", "viewer"):
        [n] = _notices(db, seeded_users[name])
        assert n.kind == "investigation_mention"
        assert n.title == f"{seeded_users['analyst'].display_name} mentioned you in “Harbour gate”"
        assert n.body.startswith("Gate logs disagree")
        assert n.link == f"/investigations/{inv}?tab=notes"
    assert _notices(db, seeded_users["analyst"]) == [], "no notice for mentioning yourself"
    assert _notices(db, seeded_users["admin"]) == []

    bell = client.get(f"{API}/notifications", headers=auth_header(tokens, "viewer")).json()
    assert [n["kind"] for n in bell] == ["investigation_mention"]


def test_restricted_investigation_mentions_reach_only_people_inside_it(client, db, seeded_users, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    inv = _investigation(client, h, is_restricted=True)  # the creator becomes the assignee
    _note(client, h, inv, "Sensitive: @investigator and @admin please review")
    assert _notices(db, seeded_users["investigator"]) == [], "not a member: must not learn the case exists"
    assert [n.kind for n in _notices(db, seeded_users["admin"])] == ["investigation_mention"]

    r = client.post(f"{API}/investigations/{inv}/members", json={"user_id": seeded_users["investigator"].id}, headers=h)
    assert r.status_code == 201, r.text
    [added] = _notices(db, seeded_users["investigator"])
    assert added.kind == "investigation_member" and "added you to “Harbour gate”" in added.title
    _note(client, h, inv, "Now @investigator can see it")
    assert [n.kind for n in _notices(db, seeded_users["investigator"])] == ["investigation_member", "investigation_mention"]


def test_inactive_and_other_organization_users_are_never_notified(client, db, seeded_users, tokens, auth_header, org_b):
    seeded_users["viewer"].is_active = False
    db.commit()
    h = auth_header(tokens, "analyst")
    inv = _investigation(client, h)
    _note(client, h, inv, "@viewer @badmin")
    assert _notices(db, seeded_users["viewer"]) == []
    badmin = db.query(User).filter_by(username="badmin").one()
    assert _notices(db, badmin) == []


def test_editing_a_note_notifies_only_newly_mentioned_people(client, db, seeded_users, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    inv = _investigation(client, h)
    note = _note(client, h, inv, "First pass, @viewer")
    r = client.patch(f"{API}/investigations/{inv}/notes/{note['id']}",
                     json={"expected_version": 1, "body": "First pass (typo fixed), @viewer and @investigator"}, headers=h)
    assert r.status_code == 200, r.text
    assert len(_notices(db, seeded_users["viewer"])) == 1, "already mentioned: not told again"
    assert [n.kind for n in _notices(db, seeded_users["investigator"])] == ["investigation_mention"]


def test_review_question_assignment_is_notified(client, db, seeded_users, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    inv = _investigation(client, h)
    q = _note(client, h, inv, "Is the second vehicle the same one?", note_kind="review_question",
              assignee_user_id=seeded_users["investigator"].id)
    [n] = _notices(db, seeded_users["investigator"])
    assert n.kind == "investigation_question" and "asked you a review question" in n.title

    r = client.patch(f"{API}/investigations/{inv}/notes/{q['id']}",
                     json={"expected_version": 1, "assignee_user_id": seeded_users["admin"].id}, headers=h)
    assert r.status_code == 200, r.text
    assert [n.kind for n in _notices(db, seeded_users["admin"])] == ["investigation_question"]
    r = client.patch(f"{API}/investigations/{inv}/notes/{q['id']}",
                     json={"expected_version": 2, "resolution_status": "resolved"}, headers=h)
    assert r.status_code == 200
    assert len(_notices(db, seeded_users["admin"])) == 1, "resolving is not a new assignment"


def test_assignment_on_create_and_on_change(client, db, seeded_users, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    inv = _investigation(client, h, assigned_user_id=seeded_users["investigator"].id, priority="high")
    [n] = _notices(db, seeded_users["investigator"])
    assert n.kind == "investigation_assigned" and n.link == f"/investigations/{inv}"
    assert n.body == "Priority high, status open."

    client.patch(f"{API}/investigations/{inv}", json={"title": "Harbour gate (renamed)"}, headers=h)
    assert len(_notices(db, seeded_users["investigator"])) == 1, "unchanged assignee: no repeat"
    client.patch(f"{API}/investigations/{inv}", json={"assigned_user_id": seeded_users["admin"].id}, headers=h)
    assert [n.title for n in _notices(db, seeded_users["admin"])] == [
        f"{seeded_users['analyst'].display_name} assigned you “Harbour gate (renamed)”"]
    assert _notices(db, seeded_users["analyst"]) == [], "assigning yourself is not news"
    client.patch(f"{API}/investigations/{inv}", json={"assigned_user_id": seeded_users["analyst"].id}, headers=h)
    assert _notices(db, seeded_users["analyst"]) == []


def test_member_role_change_is_not_a_new_membership(client, db, seeded_users, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    inv = _investigation(client, h)
    uid = seeded_users["investigator"].id
    assert client.post(f"{API}/investigations/{inv}/members", json={"user_id": uid}, headers=h).status_code == 201
    r = client.post(f"{API}/investigations/{inv}/members", json={"user_id": uid, "role": "reviewer"}, headers=h)
    assert r.status_code == 201, r.text
    assert len(_notices(db, seeded_users["investigator"])) == 1


def test_mentionable_lists_exactly_the_people_who_can_open_it(client, db, seeded_users, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    open_inv = _investigation(client, h)
    names = [u["username"] for u in client.get(f"{API}/investigations/{open_inv}/mentionable", headers=h).json()]
    assert names == ["admin", "analyst", "investigator", "viewer"]

    restricted = _investigation(client, h, is_restricted=True)
    r = client.get(f"{API}/investigations/{restricted}/mentionable", headers=h)
    assert [u["username"] for u in r.json()] == ["admin", "analyst"]
    assert set(r.json()[0]) == {"id", "username", "display_name"}
    assert client.get(f"{API}/investigations/{restricted}/mentionable", headers=auth_header(tokens, "viewer")).status_code == 404


def test_notifications_can_be_filtered_by_category(client, db, seeded_users, tokens, auth_header, test_password):
    h = auth_header(tokens, "analyst")
    inv = _investigation(client, h)
    _note(client, h, inv, "@investigator have a look")
    # A second sign-in from another browser raises an account-security notice.
    client.post(f"{API}/auth/login", json={"username_or_email": "investigator", "password": test_password},
                headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0"})
    me = auth_header(tokens, "investigator")
    everything = {n["kind"] for n in client.get(f"{API}/notifications", headers=me).json()}
    assert "investigation_mention" in everything
    only_work = client.get(f"{API}/notifications?category=investigation", headers=me).json()
    assert [n["kind"] for n in only_work] == ["investigation_mention"]
    assert all(n["kind"].startswith("security_") for n in client.get(f"{API}/notifications?category=security", headers=me).json())
    assert client.get(f"{API}/notifications?category=watchlist", headers=me).json() == []
    assert client.get(f"{API}/notifications?category=bogus", headers=me).status_code == 422


def _move(client, headers, inv, to, reason=None):
    path = {"closed": "close", "archived": "archive"}.get(to)
    if path:
        r = client.post(f"{API}/investigations/{inv}/{path}", json={"reason": reason or "Done"}, headers=headers)
    else:
        r = client.post(f"{API}/investigations/{inv}/transition", json={"to_status": to, "reason": reason}, headers=headers)
    assert r.status_code == 200, r.text


def test_sending_for_review_tells_the_reviewers_only(client, db, seeded_users, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    inv = _investigation(client, h, initial_status="open")
    for name, role in (("investigator", "reviewer"), ("viewer", "member")):
        r = client.post(f"{API}/investigations/{inv}/members", json={"user_id": seeded_users[name].id, "role": role}, headers=h)
        assert r.status_code == 201, r.text
    _move(client, h, inv, "pending_review", "Timeline complete, please check sources")

    [n] = _notices(db, seeded_users["investigator"], "investigation_review")
    assert n.title == f"{seeded_users['analyst'].display_name} sent “Harbour gate” for your review"
    assert n.body == "Timeline complete, please check sources"
    assert n.link == f"/investigations/{inv}"
    assert _notices(db, seeded_users["viewer"], "investigation_review") == []
    assert _notices(db, seeded_users["viewer"], "investigation_status") == [], "routine move: no status notice"


def test_closing_archiving_and_reopening_tell_assignee_and_members(client, db, seeded_users, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    inv = _investigation(client, h, initial_status="open", assigned_user_id=seeded_users["investigator"].id)
    r = client.post(f"{API}/investigations/{inv}/members", json={"user_id": seeded_users["viewer"].id}, headers=h)
    assert r.status_code == 201, r.text

    _move(client, h, inv, "closed", "Vessel identified; no further action")
    _move(client, h, inv, "open")
    _move(client, h, inv, "closed", "Confirmed again")
    _move(client, h, inv, "archived", "Retention")
    actor = seeded_users["analyst"].display_name
    for name in ("investigator", "viewer"):
        titles = [(n.title, n.body) for n in _notices(db, seeded_users[name], "investigation_status")]
        assert titles == [
            (f"{actor} closed “Harbour gate”", "Vessel identified; no further action"),
            (f"{actor} reopened “Harbour gate”", ""),
            (f"{actor} closed “Harbour gate”", "Confirmed again"),
            (f"{actor} archived “Harbour gate”", "Retention"),
        ]
    assert _notices(db, seeded_users["analyst"], "investigation_status") == [], "the actor is not told"


def test_status_change_through_patch_notifies_too(client, db, seeded_users, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    inv = _investigation(client, h, initial_status="open", assigned_user_id=seeded_users["investigator"].id)
    r = client.patch(f"{API}/investigations/{inv}", json={"status": "closed", "closure_reason": "Duplicate of another case"},
                     headers=h)
    assert r.status_code == 200, r.text
    [n] = _notices(db, seeded_users["investigator"], "investigation_status")
    assert n.title.endswith("closed “Harbour gate”") and n.body == "Duplicate of another case"


def test_restricted_status_notices_skip_people_outside(client, db, seeded_users, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    inv = _investigation(client, h, initial_status="open", is_restricted=True)
    r = client.post(f"{API}/investigations/{inv}/members",
                    json={"user_id": seeded_users["investigator"].id, "role": "reviewer"}, headers=h)
    assert r.status_code == 201, r.text
    _move(client, h, inv, "closed", "Closed")
    assert [n.kind for n in _notices(db, seeded_users["investigator"], "investigation_status")] == ["investigation_status"]
    assert _notices(db, seeded_users["viewer"]) == []


def test_following_an_investigation(client, db, seeded_users, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    viewer = auth_header(tokens, "viewer")
    inv = _investigation(client, h, initial_status="open")
    url = f"{API}/investigations/{inv}/follow"
    assert client.get(url, headers=viewer).json() == {"following": False, "follower_count": 0}
    for _ in range(2):  # idempotent
        r = client.put(url, headers=viewer)
        assert r.status_code == 200 and r.json() == {"following": True, "follower_count": 1}

    _note(client, h, inv, "Camera 4 was offline between 02:00 and 03:10")
    _note(client, h, inv, "@viewer please confirm the outage window")  # the mention replaces the activity notice
    _move(client, h, inv, "closed", "Outage explained")
    kinds = [(n.kind, n.title) for n in _notices(db, seeded_users["viewer"])]
    actor = seeded_users["analyst"].display_name
    assert kinds == [
        ("investigation_activity", f"{actor} added a note to “Harbour gate”"),
        ("investigation_mention", f"{actor} mentioned you in “Harbour gate”"),
        ("investigation_status", f"{actor} closed “Harbour gate”"),
    ]
    work = client.get(f"{API}/investigations/my-work", headers=viewer).json()
    assert [i["id"] for i in work["following"]] == [inv] and work["following_total"] == 1

    assert client.delete(url, headers=viewer).json() == {"following": False, "follower_count": 0}
    _note(client, h, inv, "Late addendum")
    assert len(_notices(db, seeded_users["viewer"])) == 3


def test_follow_respects_restriction(client, db, seeded_users, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    inv = _investigation(client, h, is_restricted=True)
    r = client.put(f"{API}/investigations/{inv}/follow", headers=auth_header(tokens, "viewer"))
    assert r.status_code == 404, "someone outside a restricted case cannot follow it"

    # a follower who later loses access hears nothing more
    r = client.post(f"{API}/investigations/{inv}/members", json={"user_id": seeded_users["viewer"].id}, headers=h)
    assert r.status_code == 201
    assert client.put(f"{API}/investigations/{inv}/follow", headers=auth_header(tokens, "viewer")).status_code == 200
    r = client.delete(f"{API}/investigations/{inv}/members/{seeded_users['viewer'].id}", headers=h)
    assert r.status_code in (200, 204), r.text
    _note(client, h, inv, "Internal only")
    assert [n.kind for n in _notices(db, seeded_users["viewer"])] == ["investigation_member"]


def test_list_filter_followed_by_me(client, seeded_users, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    viewer = auth_header(tokens, "viewer")
    followed = _investigation(client, h, initial_status="open")
    _investigation(client, h, initial_status="open")
    client.put(f"{API}/investigations/{followed}/follow", headers=viewer)
    mine = client.get(f"{API}/investigations?followed_by_me=true", headers=viewer).json()
    assert [i["id"] for i in mine["items"]] == [followed] and mine["total"] == 1
    assert client.get(f"{API}/investigations?followed_by_me=true", headers=h).json()["total"] == 0, "follows are per person"
    assert client.get(f"{API}/investigations", headers=viewer).json()["total"] >= 2
