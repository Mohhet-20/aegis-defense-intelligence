"""Notification preferences: background investigation notices can be muted; personal ones cannot."""
from __future__ import annotations

from app.models.watchlist import Notification

API = "/api/v1"
URL = f"{API}/notifications/preferences"


def _kinds(db, user):
    db.expire_all()
    return [n.kind for n in db.query(Notification).filter_by(user_id=user.id).order_by(Notification.created_at)]


def test_defaults_to_nothing_muted(client, tokens, auth_header):
    body = client.get(URL, headers=auth_header(tokens, "viewer")).json()
    assert [o["kind"] for o in body["options"]] == ["investigation_activity", "investigation_status", "investigation_member"]
    assert not any(o["muted"] for o in body["options"])
    assert all(o["label"] and o["description"] for o in body["options"])


def test_mute_and_unmute(client, tokens, auth_header):
    h = auth_header(tokens, "viewer")
    r = client.put(URL, json={"muted": ["investigation_status", "investigation_activity", "investigation_status"]}, headers=h)
    assert r.status_code == 200
    assert {o["kind"]: o["muted"] for o in r.json()["options"]} == {
        "investigation_activity": True, "investigation_status": True, "investigation_member": False}
    assert client.get(URL, headers=h).json() == r.json()
    r = client.put(URL, json={"muted": []}, headers=h)
    assert not any(o["muted"] for o in r.json()["options"])


def test_personal_and_security_notices_cannot_be_muted(client, tokens, auth_header):
    h = auth_header(tokens, "viewer")
    for kind in ("investigation_mention", "investigation_question", "investigation_assigned", "investigation_review",
                 "security_new_sign_in", "watchlist_match", "nonsense"):
        r = client.put(URL, json={"muted": [kind]}, headers=h)
        assert r.status_code == 422, kind
        assert kind in r.json()["detail"]


def test_muted_kinds_are_not_delivered_but_mentions_are(client, db, seeded_users, tokens, auth_header):
    analyst = auth_header(tokens, "analyst")
    viewer = auth_header(tokens, "viewer")
    assert client.put(URL, json={"muted": ["investigation_activity", "investigation_member"]}, headers=viewer).status_code == 200
    inv = client.post(f"{API}/investigations", json={"title": "Quiet case", "initial_status": "open"}, headers=analyst).json()["id"]
    assert client.post(f"{API}/investigations/{inv}/members", json={"user_id": seeded_users["viewer"].id},
                       headers=analyst).status_code == 201
    assert client.put(f"{API}/investigations/{inv}/follow", headers=viewer).status_code == 200
    for body in ("Routine update", "@viewer this one is for you"):
        assert client.post(f"{API}/investigations/{inv}/notes", json={"body": body}, headers=analyst).status_code == 201
    assert client.post(f"{API}/investigations/{inv}/close", json={"reason": "Done"}, headers=analyst).status_code == 200
    assert _kinds(db, seeded_users["viewer"]) == ["investigation_mention", "investigation_status"]


def test_preferences_need_sign_in(client):
    assert client.get(URL).status_code == 401
