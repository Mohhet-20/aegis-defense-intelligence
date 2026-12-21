"""Keyword search on the event list and export (`q`): same rule as watchlist keywords, so a
watchlist made from a search matches what the search showed."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from app.models.audit import AuditRecord

API = "/api/v1"


def _ingest(client, auth_header, tokens, source, records):
    body = json.dumps(records).encode()
    r = client.post(f"{API}/ingestion/jobs", data={"source_id": source.id},
                    files={"file": ("batch.json", body, "application/json")}, headers=auth_header(tokens, "analyst"))
    assert r.status_code == 201, r.text


def _ev(title, **extra):
    at = (datetime.now(timezone.utc) - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"event_type": "perimeter_motion", "title": title, "observed_at": at, **extra}


def _titles(client, auth_header, tokens, **params):
    r = client.get(f"{API}/events", params=params, headers=auth_header(tokens, "analyst"))
    assert r.status_code == 200, r.text
    return sorted(e["title"] for e in r.json()["items"])


def test_every_word_must_appear_in_the_title_or_description(client, auth_header, tokens, source):
    _ingest(client, auth_header, tokens, source, [
        _ev("Motion at the North Gate"),
        _ev("Fence alarm", description="near the north gate camera"),
        _ev("Motion at the south gate"),
    ])
    assert _titles(client, auth_header, tokens, q="north GATE") == ["Fence alarm", "Motion at the North Gate"]
    assert _titles(client, auth_header, tokens, q="motion gate") == ["Motion at the North Gate", "Motion at the south gate"]
    assert _titles(client, auth_header, tokens, q="   ") == _titles(client, auth_header, tokens)


def test_wildcards_are_literal_and_search_combines_with_other_filters(client, auth_header, tokens, source):
    _ingest(client, auth_header, tokens, source, [
        _ev("Fuel at 100%"),
        _ev("Fuel at 1000"),
        _ev("Fuel_cell fault", event_type="power_alarm"),
        _ev("Fuel cell fault", event_type="power_alarm"),
    ])
    assert _titles(client, auth_header, tokens, q="100%") == ["Fuel at 100%"]
    assert _titles(client, auth_header, tokens, q="fuel_cell") == ["Fuel_cell fault"]
    assert _titles(client, auth_header, tokens, q="fuel", event_type="power_alarm") == ["Fuel cell fault", "Fuel_cell fault"]


def test_too_many_words_are_refused(client, auth_header, tokens):
    r = client.get(f"{API}/events", params={"q": "a b c d e f g h i"}, headers=auth_header(tokens, "analyst"))
    assert r.status_code == 422 and "at most 8" in r.json()["detail"]
    r = client.get(f"{API}/events", params={"q": "x" * 201}, headers=auth_header(tokens, "analyst"))
    assert r.status_code == 422


def test_export_applies_the_search_and_records_it(client, auth_header, tokens, source, db):
    _ingest(client, auth_header, tokens, source, [_ev("Convoy on route 4"), _ev("Truck on route 6")])
    r = client.get(f"{API}/events/export", params={"q": "convoy", "format": "json"}, headers=auth_header(tokens, "analyst"))
    assert r.status_code == 200, r.text
    assert [e["title"] for e in json.loads(r.content)] == ["Convoy on route 4"]
    rec = db.query(AuditRecord).filter_by(action="event.export").order_by(AuditRecord.created_at.desc()).first()
    assert rec.context_metadata["filters"]["q"] == "convoy"
