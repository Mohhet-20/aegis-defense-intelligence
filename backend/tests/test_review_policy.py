"""Organization review policy: with two-person publishing on, an assessment's author cannot publish
it; anyone else with assessment:manage can. Off by default; changing it is audited."""
from __future__ import annotations

from app.models.audit import AuditRecord

API = "/api/v1"


def _in_review(client, h) -> str:
    aid = client.post(f"{API}/assessments", json={"title": "T", "question": "Q?"}, headers=h).json()["id"]
    assert client.patch(f"{API}/assessments/{aid}", json={"status": "in_review"}, headers=h).status_code == 200
    return aid


def _set(client, h, on: bool):
    return client.put(f"{API}/organization/review-policy", json={"assessment_publish_requires_second_person": on}, headers=h)


def test_off_by_default_and_readable_by_assessment_readers(client, seeded_users, tokens, auth_header):
    for role in ("viewer", "analyst", "admin"):
        r = client.get(f"{API}/organization/review-policy", headers=auth_header(tokens, role))
        assert r.status_code == 200 and r.json() == {"assessment_publish_requires_second_person": False}, role
    h = auth_header(tokens, "analyst")
    aid = _in_review(client, h)
    assert client.patch(f"{API}/assessments/{aid}", json={"status": "published"}, headers=h).status_code == 200


def test_only_administrators_change_it_and_changes_are_audited(client, db, seeded_users, tokens, auth_header):
    assert _set(client, auth_header(tokens, "analyst"), True).status_code == 403
    r = _set(client, auth_header(tokens, "admin"), True)
    assert r.status_code == 200 and r.json() == {"assessment_publish_requires_second_person": True}
    _set(client, auth_header(tokens, "admin"), True)  # unchanged: no second record
    rows = db.query(AuditRecord).filter_by(action="org.review_policy_updated").all()
    assert [r.context_metadata for r in rows] == [{"assessment_publish_requires_second_person": {"before": False, "after": True}}]


def test_author_cannot_publish_but_a_colleague_can(client, db, seeded_users, tokens, auth_header):
    _set(client, auth_header(tokens, "admin"), True)
    author = auth_header(tokens, "analyst")
    aid = _in_review(client, author)

    refused = client.patch(f"{API}/assessments/{aid}", json={"status": "published"}, headers=author)
    assert refused.status_code == 403
    assert "second person" in refused.json()["detail"]
    assert client.get(f"{API}/assessments/{aid}", headers=author).json()["status"] == "in_review"
    assert client.get(f"{API}/assessments/{aid}/revisions", headers=author).json()[-1]["snapshot"]["status"] == "draft", \
        "a refused publish writes no revision"

    other = client.patch(f"{API}/assessments/{aid}", json={"status": "published"}, headers=auth_header(tokens, "investigator"))
    assert other.status_code == 200 and other.json()["status"] == "published"
    actors = [(r.action, r.actor_user_id) for r in db.query(AuditRecord).filter_by(target_id=aid, action="assessment.update")]
    assert ("assessment.update", seeded_users["investigator"].id) in actors


def test_policy_applies_to_administrators_and_only_to_publishing(client, seeded_users, tokens, auth_header):
    admin = auth_header(tokens, "admin")
    _set(client, admin, True)
    aid = _in_review(client, admin)
    assert client.patch(f"{API}/assessments/{aid}", json={"status": "published"}, headers=admin).status_code == 403
    assert client.patch(f"{API}/assessments/{aid}", json={"summary": "still editable"}, headers=admin).status_code == 200
    assert client.patch(f"{API}/assessments/{aid}", json={"status": "draft"}, headers=admin).status_code == 200

    _set(client, admin, False)
    assert client.patch(f"{API}/assessments/{aid}", json={"status": "in_review"}, headers=admin).status_code == 200
    assert client.patch(f"{API}/assessments/{aid}", json={"status": "published"}, headers=admin).status_code == 200


def test_policy_is_per_organization(client, seeded_users, tokens, auth_header, b_headers):
    _set(client, b_headers, True)
    assert client.get(f"{API}/organization/review-policy", headers=auth_header(tokens, "admin")).json() == {
        "assessment_publish_requires_second_person": False}
    h = auth_header(tokens, "analyst")
    aid = _in_review(client, h)
    assert client.patch(f"{API}/assessments/{aid}", json={"status": "published"}, headers=h).status_code == 200
