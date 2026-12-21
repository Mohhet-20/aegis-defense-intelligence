"""Dashboard summary: every figure must be a real aggregate against the
real database, never a hardcoded placeholder (Rule 3)."""
from __future__ import annotations

import io


def test_dashboard_summary_reflects_real_counts(client, seeded_users, tokens, source, auth_header):
    response = client.get("/api/v1/dashboard/summary", headers=auth_header(tokens, "viewer"))
    assert response.status_code == 200
    body = response.json()
    assert body["total_events"] == 0
    assert body["active_sources"] == 1
    assert body["synthetic_data_present"] is False

    content = b'[{"event_type": "test_event", "title": "Counted event", "observed_at": "2026-01-01T00:00:00Z"}]'
    client.post(
        "/api/v1/ingestion/jobs",
        data={"source_id": source.id},
        files={"file": ("upload.json", io.BytesIO(content), "application/json")},
        headers=auth_header(tokens, "analyst"),
    )

    response = client.get("/api/v1/dashboard/summary", headers=auth_header(tokens, "viewer"))
    body = response.json()
    assert body["total_events"] == 1
    assert body["ingestion_jobs_last_24h"] == 1
    # This event came from a real upload, not the seed script -- the
    # synthetic indicator must stay false.
    assert body["synthetic_data_present"] is False


def test_dashboard_open_to_every_role(client, seeded_users, tokens, auth_header):
    for role in ("admin", "analyst", "investigator", "viewer"):
        response = client.get("/api/v1/dashboard/summary", headers=auth_header(tokens, role))
        assert response.status_code == 200


def test_dashboard_activity_buckets_by_utc_day_and_priority(client, seeded_users, tokens, source, auth_header):
    """Daily counts cover a fixed window with zero days filled in, bucket by the
    observed time in UTC, and the priority mix covers the same events."""
    from datetime import datetime, timedelta, timezone
    import json

    now = datetime.now(timezone.utc)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    records = [
        # Two today (one at 00:00:00 exactly: the inclusive day start), one 3 days ago.
        {"event_type": "t", "title": "a", "observed_at": today.isoformat(), "severity": "critical"},
        {"event_type": "t", "title": "b", "observed_at": min(now, today + timedelta(minutes=1)).isoformat()},
        {"event_type": "t", "title": "c", "observed_at": (today - timedelta(days=3, hours=-1)).isoformat(), "severity": "low"},
        # Outside the 14-day window: counted in the total, not in the activity.
        {"event_type": "t", "title": "old", "observed_at": (today - timedelta(days=30)).isoformat(), "severity": "high"},
    ]
    r = client.post(
        "/api/v1/ingestion/jobs",
        data={"source_id": source.id},
        files={"file": ("upload.json", io.BytesIO(json.dumps(records).encode()), "application/json")},
        headers=auth_header(tokens, "analyst"),
    )
    assert r.status_code in (200, 201, 202), r.text

    body = client.get("/api/v1/dashboard/summary", headers=auth_header(tokens, "viewer")).json()
    assert body["total_events"] == 4
    days = body["events_by_day"]
    assert body["window_days"] == len(days) == 14
    assert days[-1] == {"date": today.date().isoformat(), "count": 2}
    assert days[-4] == {"date": (today - timedelta(days=3)).date().isoformat(), "count": 1}
    assert sum(d["count"] for d in days) == 3
    assert [d["date"] for d in days] == sorted(d["date"] for d in days)
    assert {p["priority"]: p["count"] for p in body["events_by_priority"]} == {"critical": 1, "low": 1, "unset": 1}


def test_dashboard_activity_is_scoped_to_the_organization(client, seeded_users, tokens, auth_header):
    body = client.get("/api/v1/dashboard/summary", headers=auth_header(tokens, "viewer")).json()
    assert sum(d["count"] for d in body["events_by_day"]) == 0
    assert body["events_by_priority"] == []
