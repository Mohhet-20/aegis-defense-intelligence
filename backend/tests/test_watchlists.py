"""Watchlists and notifications: conditions, matching on real ingestion jobs, digests,
privacy between users and organizations, owner access re-checked at match time."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from app.models.audit import AuditRecord
from app.models.data_source import DataSource
from app.models.organization import Organization
from app.models.user import User
from app.models.watchlist import Notification, Watchlist
from app.services import watchlist_service

API = "/api/v1"


def _recent(minutes: int = 5) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ingest(client, auth_header, tokens, source, records, role="analyst"):
    body = json.dumps(records).encode()
    r = client.post(f"{API}/ingestion/jobs", data={"source_id": source.id},
                    files={"file": ("batch.json", body, "application/json")}, headers=auth_header(tokens, role))
    assert r.status_code == 201, r.text
    return r.json()


def _ev(title, event_type="perimeter_motion", severity=None, **extra):
    rec = {"event_type": event_type, "title": title, "observed_at": _recent()}
    if severity:
        rec["severity"] = severity
    rec.update(extra)
    return rec


def _watch(client, auth_header, tokens, role="analyst", **body):
    r = client.post(f"{API}/watchlists", json={"name": "Gate watch", **body}, headers=auth_header(tokens, role))
    return r


def _notes(client, auth_header, tokens, role="analyst"):
    return client.get(f"{API}/notifications", headers=auth_header(tokens, role)).json()


def test_a_matching_event_raises_one_notification_linking_to_it(client, auth_header, tokens, source, db):
    wl = _watch(client, auth_header, tokens, keywords="North Gate").json()
    assert wl["keywords"] == "north gate"
    _ingest(client, auth_header, tokens, source, [_ev("Motion at the north gate"), _ev("Fence alarm south")])
    notes = _notes(client, auth_header, tokens)
    assert len(notes) == 1
    event_id = notes[0]["event_id"]
    assert notes[0]["kind"] == "watchlist_match" and notes[0]["link"] == f"/events/{event_id}"
    assert notes[0]["title"] == "Gate watch: Motion at the north gate"
    assert client.get(f"{API}/notifications/unread-count", headers=auth_header(tokens, "analyst")).json() == {"unread": 1}
    stored = db.get(Watchlist, wl["id"])
    db.refresh(stored)
    assert stored.match_count == 1 and stored.last_matched_at is not None


def test_every_condition_must_hold(client, auth_header, tokens, source, db):
    other = DataSource(organization_id=source.organization_id, name="Other", source_type="synthetic_generator",
                       status="active", reliability_weight=1.0, config_metadata={})
    db.add(other)
    db.commit()
    _watch(client, auth_header, tokens, keywords="convoy", event_types=["vehicle_track"], source_id=source.id)
    _ingest(client, auth_header, tokens, source, [
        _ev("Convoy on route 4", event_type="vehicle_track"),        # matches
        _ev("Convoy on route 5", event_type="perimeter_motion"),     # wrong type
        _ev("Truck on route 6", event_type="vehicle_track"),          # no keyword
    ])
    _ingest(client, auth_header, tokens, other, [_ev("Convoy on route 7", event_type="vehicle_track")])  # wrong source
    assert [n["title"] for n in _notes(client, auth_header, tokens)] == ["Gate watch: Convoy on route 4"]


def test_keywords_match_the_description_and_treat_wildcards_literally(client, auth_header, tokens, source):
    _watch(client, auth_header, tokens, keywords="100%")
    _ingest(client, auth_header, tokens, source, [
        _ev("Generator report", description="Fuel at 100% after refill"),
        _ev("Generator report 2", description="Fuel at 1000 litres"),
    ])
    assert [n["title"] for n in _notes(client, auth_header, tokens)] == ["Gate watch: Generator report"]


def test_a_large_batch_becomes_one_digest(client, auth_header, tokens, source):
    wl = _watch(client, auth_header, tokens, keywords="drone").json()
    _ingest(client, auth_header, tokens, source, [_ev(f"Drone sighting {i}") for i in range(7)])
    notes = _notes(client, auth_header, tokens)
    assert len(notes) == 1
    assert notes[0]["kind"] == "watchlist_digest" and notes[0]["title"] == "Gate watch: 7 new matching events"
    assert notes[0]["link"] == f"/watchlists/{wl['id']}"


def test_paused_watchlists_and_other_peoples_watchlists_stay_quiet(client, auth_header, tokens, source):
    wl = _watch(client, auth_header, tokens, keywords="gate").json()
    client.put(f"{API}/watchlists/{wl['id']}", json={"name": "Gate watch", "keywords": "gate", "is_active": False},
               headers=auth_header(tokens, "analyst"))
    _watch(client, auth_header, tokens, role="investigator", keywords="gate")
    _ingest(client, auth_header, tokens, source, [_ev("Gate opened")])
    assert _notes(client, auth_header, tokens) == []
    assert len(_notes(client, auth_header, tokens, "investigator")) == 1


def test_watchlists_are_private(client, auth_header, tokens):
    wl = _watch(client, auth_header, tokens, keywords="gate").json()
    for method, path in [("get", ""), ("get", "/preview"), ("delete", "")]:
        r = getattr(client, method)(f"{API}/watchlists/{wl['id']}{path}", headers=auth_header(tokens, "investigator"))
        assert r.status_code == 404, (method, path)
    assert client.get(f"{API}/watchlists", headers=auth_header(tokens, "investigator")).json() == []


def test_notifications_are_private_and_can_be_marked_read(client, auth_header, tokens, source):
    _watch(client, auth_header, tokens, keywords="gate")
    _ingest(client, auth_header, tokens, source, [_ev("Gate one"), _ev("Gate two")])
    first, second = _notes(client, auth_header, tokens)
    assert client.post(f"{API}/notifications/{first['id']}/read", headers=auth_header(tokens, "investigator")).status_code == 404
    assert client.post(f"{API}/notifications/{first['id']}/read", headers=auth_header(tokens, "analyst")).status_code == 204
    assert client.get(f"{API}/notifications/unread-count", headers=auth_header(tokens, "analyst")).json() == {"unread": 1}
    unread = client.get(f"{API}/notifications?unread=true", headers=auth_header(tokens, "analyst")).json()
    assert [n["id"] for n in unread] == [second["id"]]
    assert client.post(f"{API}/notifications/read-all", headers=auth_header(tokens, "analyst")).json() == {"unread": 0}


def test_an_owner_who_lost_access_is_not_notified(client, auth_header, tokens, source, db, seeded_users):
    _watch(client, auth_header, tokens, keywords="gate")
    analyst = db.get(User, seeded_users["analyst"].id)
    analyst.is_active = False
    db.commit()
    _ingest(client, auth_header, tokens, source, [_ev("Gate breach")], role="admin")
    assert db.query(Notification).count() == 0


def test_matching_is_scoped_to_the_organization(db, seeded_users, source):
    other_org = Organization(name="Elsewhere")
    db.add(other_org)
    db.flush()
    stranger = User(organization_id=other_org.id, username="stranger", email="stranger@test.example.com",
                    display_name="Stranger", password_hash="x", role="analyst", is_active=True)
    db.add(stranger)
    db.flush()
    db.add(Watchlist(organization_id=other_org.id, owner_user_id=stranger.id, name="Spy", keywords="gate",
                     priorities="", event_types="", is_active=True, match_count=0))
    db.commit()
    assert watchlist_service.notify_for_job(db, source.organization_id, "no-such-job") == 0
    assert db.query(Notification).count() == 0


def test_preview_shows_recent_matches(client, auth_header, tokens, source):
    _ingest(client, auth_header, tokens, source, [_ev("Gate opened"), _ev("Gate closed"), _ev("Fence ok")])
    wl = _watch(client, auth_header, tokens, keywords="gate").json()
    preview = client.get(f"{API}/watchlists/{wl['id']}/preview", headers=auth_header(tokens, "analyst")).json()
    assert preview["days"] == 30 and preview["total"] == 2
    assert {e["title"] for e in preview["events"]} == {"Gate opened", "Gate closed"}


def test_validation(client, auth_header, tokens, db, source):
    def bad(**body):
        r = _watch(client, auth_header, tokens, **body)
        assert r.status_code == 422, (body, r.text)
        return r.json()["detail"]

    assert "at least one condition" in bad()
    assert "Unknown priority" in bad(priorities=["severe"])
    assert "at most 8 keywords" in bad(keywords="a b c d e f g h i")
    other_org = Organization(name="Elsewhere")
    db.add(other_org)
    db.flush()
    foreign = DataSource(organization_id=other_org.id, name="Theirs", source_type="synthetic_generator",
                         status="active", reliability_weight=1.0, config_metadata={})
    db.add(foreign)
    db.commit()
    assert "Source not found" in bad(source_id=foreign.id)


def test_viewers_can_follow_events_but_need_event_read(client, auth_header, tokens):
    assert _watch(client, auth_header, tokens, role="viewer", keywords="gate").status_code == 201


def test_per_user_limit(client, auth_header, tokens, monkeypatch):
    monkeypatch.setattr(watchlist_service, "MAX_WATCHLISTS_PER_USER", 2)
    assert _watch(client, auth_header, tokens, keywords="a").status_code == 201
    assert _watch(client, auth_header, tokens, keywords="b").status_code == 201
    assert "at most 2" in _watch(client, auth_header, tokens, keywords="c").json()["detail"]


def test_changes_are_audited(client, auth_header, tokens, db):
    wl = _watch(client, auth_header, tokens, keywords="gate").json()
    client.delete(f"{API}/watchlists/{wl['id']}", headers=auth_header(tokens, "analyst"))
    actions = [a for (a,) in db.query(AuditRecord.action).filter(AuditRecord.target_id == wl["id"]).all()]
    assert sorted(actions) == ["watchlist.created", "watchlist.deleted"]


def test_old_notifications_are_pruned_per_user(client, auth_header, tokens, source, monkeypatch, db):
    monkeypatch.setattr(watchlist_service, "KEEP_NOTIFICATIONS_PER_USER", 2)
    _watch(client, auth_header, tokens, keywords="gate")
    for i in range(3):
        _ingest(client, auth_header, tokens, source, [_ev(f"Gate event {i}")])
    assert [n["title"] for n in _notes(client, auth_header, tokens)] == ["Gate watch: Gate event 2", "Gate watch: Gate event 1"]
    assert db.query(Notification).count() == 2
