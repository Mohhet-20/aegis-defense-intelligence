"""Quick find (GET /search/quick): title/id lookup for the command palette, filtered
exactly like opening each result -- role permissions, organization, investigation
membership, evidence restriction and scenario visibility."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest

from app.models.event import Event
from app.models.evidence import Evidence
from app.models.investigation import Investigation
from app.models.scenario import Scenario
from app.models.sensor import Sensor

API = "/api/v1/search/quick"


@pytest.fixture()
def records(db, org, source, org_b, seeded_users):
    now = datetime.now(timezone.utc)
    open_inv = Investigation(organization_id=org.id, title="Harbor crane anomaly")
    secret_inv = Investigation(organization_id=org.id, title="Harbor restricted inquiry", is_restricted=True)
    other_org_inv = Investigation(organization_id=org_b.id, title="Harbor in another org")
    db.add_all([open_inv, secret_inv, other_org_inv])
    db.flush()
    db.add_all([
        Event(organization_id=org.id, source_id=source.id, event_type="perimeter_motion", title="Harbor gate motion",
              observed_at=now, ingested_at=now, data_origin="user_upload"),
        Evidence(organization_id=org.id, evidence_type="document", title="Harbor manifest (internal)", content="manifest text"),
        Evidence(organization_id=org.id, evidence_type="document", title="Harbor manifest (restricted)", content="manifest text",
                 access_classification="restricted"),
        Sensor(organization_id=org.id, source_id=source.id, name="Harbor camera 2", sensor_type="camera", status="active"),
        Scenario(organization_id=org.id, lineage_id=str(uuid.uuid4()), simulator_id="queue_v1", simulator_version="1", owner_user_id=seeded_users["admin"].id, title="Harbor what-if (hidden case)", investigation_id=secret_inv.id),
        Scenario(organization_id=org.id, lineage_id=str(uuid.uuid4()), simulator_id="queue_v1", simulator_version="1", owner_user_id=seeded_users["admin"].id, title="Harbor what-if (open)"),
    ])
    db.commit()
    return {"open": open_inv, "secret": secret_inv, "other": other_org_inv}


def _titles(client, headers, q="harbor"):
    r = client.get(API, params={"q": q}, headers=headers)
    assert r.status_code == 200, r.text
    return {(h["type"], h["title"]) for h in r.json()}


def test_finds_across_types_with_links(client, tokens, auth_header, records):
    hits = client.get(API, params={"q": "HARBOR"}, headers=auth_header(tokens, "admin")).json()
    by_title = {h["title"]: h for h in hits}
    assert by_title["Harbor crane anomaly"]["url"] == f"/investigations/{records['open'].id}"
    assert by_title["Harbor gate motion"]["type"] == "event" and by_title["Harbor gate motion"]["detail"] == "perimeter_motion"
    assert by_title["Harbor camera 2"]["url"].startswith("/sensors/")
    assert by_title["Harbor what-if (open)"]["simulated"] is True
    # An administrator may open the restricted investigation and restricted evidence.
    assert "Harbor restricted inquiry" in by_title and "Harbor manifest (restricted)" in by_title


def test_other_organizations_are_never_returned(client, tokens, auth_header, records):
    assert ("investigation", "Harbor in another org") not in _titles(client, auth_header(tokens, "admin"))


def test_restricted_investigation_and_its_scenario_are_hidden_from_non_members(client, tokens, auth_header, records):
    seen = _titles(client, auth_header(tokens, "analyst"))
    assert ("investigation", "Harbor crane anomaly") in seen
    assert ("investigation", "Harbor restricted inquiry") not in seen
    assert ("scenario", "Harbor what-if (hidden case)") not in seen
    assert ("scenario", "Harbor what-if (open)") in seen


def test_restricted_evidence_and_unpermitted_types_are_hidden_from_viewers(client, tokens, auth_header, records):
    seen = _titles(client, auth_header(tokens, "viewer"))
    assert ("evidence", "Harbor manifest (restricted)") not in seen
    # Whatever a viewer sees, each type must be one their role may read.
    from app.core.security import Role, has_permission
    from app.services.quick_find_service import TYPES
    allowed = {t.key for t in TYPES if has_permission(Role.VIEWER, t.permission)}
    assert {t for t, _ in seen} <= allowed


def test_id_prefix_finds_a_record(client, tokens, auth_header, records):
    prefix = records["open"].id[:8]
    hits = client.get(API, params={"q": prefix}, headers=auth_header(tokens, "admin")).json()
    assert any(h["id"] == records["open"].id for h in hits)


@pytest.mark.parametrize("q", ["h", "%", "_", "%_%", "\\"])
def test_short_and_wildcard_queries_match_nothing_extra(client, tokens, auth_header, records, q):
    # One character returns nothing; LIKE wildcards are matched literally, not as "everything".
    assert client.get(API, params={"q": q}, headers=auth_header(tokens, "admin")).json() == []


def test_requires_sign_in_and_caps_per_type(client, tokens, auth_header, db, org, source):
    assert client.get(API, params={"q": "harbor"}).status_code == 401
    now = datetime.now(timezone.utc)
    db.add_all([Event(organization_id=org.id, source_id=source.id, event_type="t", title=f"Pier event {i}",
                      observed_at=now, ingested_at=now, data_origin="user_upload") for i in range(12)])
    db.commit()
    hits = client.get(API, params={"q": "pier"}, headers=auth_header(tokens, "admin")).json()
    assert len([h for h in hits if h["type"] == "event"]) == 5
