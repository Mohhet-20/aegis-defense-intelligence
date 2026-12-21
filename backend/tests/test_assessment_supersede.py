"""Superseding a published assessment: POST /assessments/{id}/supersede creates a new draft copied
from it (content and evidence links), the old one keeps its judgment, records the reason in its
version history and points at its replacement, and from then on only its status can change."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest
from sqlalchemy.orm.attributes import set_committed_value

from app.models.assessment import Assessment
from app.models.audit import AuditRecord
from app.models.event import Event
from app.services import assessment_service

API = "/api/v1/assessments"


def _published(client, headers, db, org, source) -> tuple[str, str]:
    event = Event(organization_id=org.id, source_id=source.id, event_type="perimeter_motion", title="Gate motion",
                  observed_at=datetime(2026, 1, 1, tzinfo=timezone.utc), ingested_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                  data_origin="user_upload")
    db.add(event)
    db.commit()
    created = client.post(API, json={
        "title": "North gate activity", "question": "Is the north gate used at night?",
        "summary": "Activity is routine maintenance.", "assumptions": ["Camera clock is accurate."],
        "information_gaps": ["No access-log data."], "confidence_level": "moderate",
        "confidence_rationale": "Two consistent sources.",
    }, headers=headers)
    assert created.status_code == 201, created.text
    aid = created.json()["id"]
    linked = client.post(f"{API}/{aid}/evidence", json={"role": "supporting", "event_id": event.id, "note": "night motion"}, headers=headers)
    assert linked.status_code == 201, linked.text
    for step in ("in_review", "published"):
        assert client.patch(f"{API}/{aid}", json={"status": step}, headers=headers).status_code == 200
    return aid, event.id


def test_supersede_creates_a_draft_copy_and_links_both_ways(client, seeded_users, tokens, auth_header, db, org, source):
    h = auth_header(tokens, "analyst")
    old_id, event_id = _published(client, h, db, org, source)
    old_version = client.get(f"{API}/{old_id}", headers=h).json()["version"]

    r = client.post(f"{API}/{old_id}/supersede", json={"reason": "  New access-log data   changes the picture. "}, headers=h)
    assert r.status_code == 201, r.text
    new = r.json()
    assert new["status"] == "draft" and new["version"] == 1
    assert new["supersedes_assessment_id"] == old_id
    assert new["author_user_id"] == seeded_users["analyst"].id
    for field in ("title", "question", "summary", "assumptions", "information_gaps", "confidence_level", "confidence_rationale"):
        assert new[field] == client.get(f"{API}/{old_id}", headers=h).json()[field], field

    links = client.get(f"{API}/{new['id']}/evidence", headers=h).json()
    assert [(link["event_id"], link["role"], link["note"]) for link in links] == [(event_id, "supporting", "night motion")]

    old = client.get(f"{API}/{old_id}", headers=h).json()
    assert old["superseded_by_assessment_id"] == new["id"]
    assert old["status"] == "published", "the old judgment is kept as it was published"
    assert old["version"] == old_version + 1
    assert client.get(f"{API}/{new['id']}", headers=h).json()["supersedes_assessment_id"] == old_id

    history = client.get(f"{API}/{old_id}/revisions", headers=h).json()
    assert history[-1]["change_note"] == "Superseded: New access-log data changes the picture."
    assert history[-1]["snapshot"]["status"] == "published"

    audit = {(a.action, a.target_id): a.context_metadata for a in db.query(AuditRecord).filter(AuditRecord.action.in_(["assessment.supersede", "assessment.create"]))}
    assert audit[("assessment.supersede", old_id)] == {"superseded_by_assessment_id": new["id"], "reason": "New access-log data changes the picture."}
    assert audit[("assessment.create", new["id"])] == {"supersedes_assessment_id": old_id}


def test_superseded_assessment_accepts_status_changes_only(client, seeded_users, tokens, auth_header, db, org, source):
    h = auth_header(tokens, "analyst")
    old_id, event_id = _published(client, h, db, org, source)
    assert client.post(f"{API}/{old_id}/supersede", json={"reason": "Correction"}, headers=h).status_code == 201

    edit = client.patch(f"{API}/{old_id}", json={"summary": "Rewritten"}, headers=h)
    assert edit.status_code == 400 and "replacement" in edit.json()["detail"]
    link = client.post(f"{API}/{old_id}/evidence", json={"role": "contradicting", "event_id": event_id}, headers=h)
    assert link.status_code == 400 and "replacement" in link.json()["detail"]
    archived = client.patch(f"{API}/{old_id}", json={"status": "archived", "change_note": "Replaced"}, headers=h)
    assert archived.status_code == 200 and archived.json()["status"] == "archived"


def test_supersede_twice_is_a_conflict(client, seeded_users, tokens, auth_header, db, org, source):
    h = auth_header(tokens, "analyst")
    old_id, _ = _published(client, h, db, org, source)
    assert client.post(f"{API}/{old_id}/supersede", json={"reason": "First"}, headers=h).status_code == 201
    again = client.post(f"{API}/{old_id}/supersede", json={"reason": "Second"}, headers=h)
    assert again.status_code == 409
    assert db.query(Assessment).filter(Assessment.organization_id == org.id).count() == 2


def test_concurrent_claim_loses_cleanly(db, org, seeded_users):
    """Two requests read the assessment before either commits: the atomic claim lets one win and
    rolls the other back without leaving an orphan draft."""
    a = assessment_service.create_assessment(db, organization_id=org.id, title="T", question="Q?", author_user_id=seeded_users["analyst"].id)
    for step in ("in_review", "published"):
        a = assessment_service.update_assessment(db, a, actor_user_id=None, status=step)
    winner = assessment_service.supersede_assessment(db, a, actor_user_id=None, reason="first")
    set_committed_value(a, "superseded_by_assessment_id", None)  # stale, as a concurrent request read it
    with pytest.raises(assessment_service.SupersedeConflict):
        assessment_service.supersede_assessment(db, a, actor_user_id=None, reason="second")
    ids = {x.id for x in db.query(Assessment).filter(Assessment.organization_id == org.id)}
    assert ids == {a.id, winner.id}
    db.expire_all()
    assert db.get(Assessment, a.id).superseded_by_assessment_id == winner.id


@pytest.mark.parametrize("status", ["draft", "in_review"])
def test_only_published_or_archived_can_be_superseded(client, seeded_users, tokens, auth_header, status):
    h = auth_header(tokens, "analyst")
    aid = client.post(API, json={"title": "T", "question": "Q?"}, headers=h).json()["id"]
    if status == "in_review":
        client.patch(f"{API}/{aid}", json={"status": "in_review"}, headers=h)
    r = client.post(f"{API}/{aid}/supersede", json={"reason": "Too early"}, headers=h)
    assert r.status_code == 400 and "edit it directly" in r.json()["detail"]


def test_reason_is_required_and_meaningful(client, seeded_users, tokens, auth_header, db, org, source):
    h = auth_header(tokens, "analyst")
    old_id, _ = _published(client, h, db, org, source)
    for body in ({}, {"reason": "   "}, {"reason": "ok"}, {"reason": "x" * 481}):
        assert client.post(f"{API}/{old_id}/supersede", json=body, headers=h).status_code == 422, body


def test_viewer_and_other_organizations_cannot_supersede(client, seeded_users, tokens, auth_header, db, org, source, b_headers):
    h = auth_header(tokens, "analyst")
    old_id, _ = _published(client, h, db, org, source)
    assert client.post(f"{API}/{old_id}/supersede", json={"reason": "Viewer try"}, headers=auth_header(tokens, "viewer")).status_code == 403
    assert client.post(f"{API}/{old_id}/supersede", json={"reason": "Other org"}, headers=b_headers).status_code == 404
    assert client.get(f"{API}/{old_id}", headers=h).json()["superseded_by_assessment_id"] is None
