"""Organization investigation templates: administrators define them, everyone in the organization can
start a case from them, other organizations never see them, and cases keep what they copied."""
from __future__ import annotations

from app.models.audit import AuditRecord
from app.services.investigation_templates import BY_KEY, MAX_ORG_TEMPLATES

API = "/api/v1"
BODY = {
    "name": "Drone sighting",
    "description": "An unidentified drone was seen near a site.",
    "priority": "high",
    "tags": ["Drone", " airspace ", "drone"],
    "purpose": "Identify the drone and its operator.",
    "tasks": ["Collect witness reports", "  Check   airspace logs ", "", "Collect witness reports"],
}


def _create(client, tokens, auth_header, **over):
    return client.post(f"{API}/investigations/templates", json={**BODY, **over}, headers=auth_header(tokens, "admin"))


def test_admin_creates_a_template_and_it_is_listed_after_the_built_ins(client, db, tokens, auth_header):
    r = _create(client, tokens, auth_header)
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["source"] == "organization" and t["key"] == f"org:{t['id']}"
    assert t["tags"] == ["drone", "airspace"]  # normalised, de-duplicated
    assert t["tasks"] == ["Collect witness reports", "Check airspace logs"]
    listed = client.get(f"{API}/investigations/templates", headers=auth_header(tokens, "viewer")).json()
    assert [x["key"] for x in listed] == [*BY_KEY, t["key"]]
    assert all(x["source"] == "built_in" and x["id"] is None for x in listed[:len(BY_KEY)])
    [audit] = db.query(AuditRecord).filter_by(action="investigation_template.create", target_id=t["id"]).all()
    assert audit.context_metadata == {"name": "Drone sighting", "tasks": 2}


def test_only_administrators_manage_templates(client, tokens, auth_header):
    for role in ("analyst", "investigator", "viewer"):
        r = client.post(f"{API}/investigations/templates", json=BODY, headers=auth_header(tokens, role))
        assert r.status_code == 403, role
    tid = _create(client, tokens, auth_header).json()["id"]
    h = auth_header(tokens, "analyst")
    assert client.patch(f"{API}/investigations/templates/{tid}", json={"name": "x"}, headers=h).status_code == 403
    assert client.delete(f"{API}/investigations/templates/{tid}", headers=h).status_code == 403


def test_names_must_be_unique_including_built_ins(client, tokens, auth_header):
    assert _create(client, tokens, auth_header).status_code == 201
    assert _create(client, tokens, auth_header, name="drone  SIGHTING").status_code == 409
    assert _create(client, tokens, auth_header, name="Perimeter intrusion").status_code == 409
    other = _create(client, tokens, auth_header, name="Other").json()
    r = client.patch(f"{API}/investigations/templates/{other['id']}", json={"name": "Drone sighting"},
                     headers=auth_header(tokens, "admin"))
    assert r.status_code == 409


def test_invalid_fields_are_refused(client, tokens, auth_header):
    assert _create(client, tokens, auth_header, priority="extreme").status_code == 422
    assert _create(client, tokens, auth_header, name="   ").status_code == 422
    assert _create(client, tokens, auth_header, tasks=[f"t{i}" for i in range(21)]).status_code == 422
    assert _create(client, tokens, auth_header, tags=[f"g{i}" for i in range(11)]).status_code == 422
    assert _create(client, tokens, auth_header, tasks=["x" * 301]).status_code == 422


def test_creating_a_case_from_an_org_template(client, db, tokens, auth_header):
    t = _create(client, tokens, auth_header).json()
    h = auth_header(tokens, "analyst")
    r = client.post(f"{API}/investigations", json={"title": "Drone over gate 3", "template": t["key"]}, headers=h)
    assert r.status_code == 201, r.text
    inv = r.json()
    assert inv["priority"] == "high" and inv["purpose"] == t["purpose"] and inv["tags"] == ["drone", "airspace"]
    tasks = client.get(f"{API}/investigations/{inv['id']}/tasks", headers=h).json()
    assert [x["title"] for x in tasks] == t["tasks"]
    [audit] = db.query(AuditRecord).filter_by(target_id=inv["id"], action="investigation.tasks_from_template").all()
    assert audit.context_metadata["template"] == t["key"]


def test_editing_or_deleting_a_template_does_not_change_existing_cases(client, db, tokens, auth_header):
    a = auth_header(tokens, "admin")
    t = _create(client, tokens, auth_header).json()
    inv = client.post(f"{API}/investigations", json={"title": "Before", "template": t["key"]}, headers=a).json()
    r = client.patch(f"{API}/investigations/templates/{t['id']}",
                     json={"priority": "low", "tasks": ["Only one"], "purpose": "New"}, headers=a)
    assert r.status_code == 200 and r.json()["tasks"] == ["Only one"] and r.json()["name"] == "Drone sighting"
    [audit] = db.query(AuditRecord).filter_by(action="investigation_template.update", target_id=t["id"]).all()
    assert audit.context_metadata["changes"]["priority"] == {"before": "high", "after": "low"}
    assert audit.context_metadata["changes"]["tasks"] == "changed"
    assert client.delete(f"{API}/investigations/templates/{t['id']}", headers=a).status_code == 204
    assert client.get(f"{API}/investigations/{inv['id']}", headers=a).json()["priority"] == "high"
    assert len(client.get(f"{API}/investigations/{inv['id']}/tasks", headers=a).json()) == 2
    assert [x["key"] for x in client.get(f"{API}/investigations/templates", headers=a).json()] == list(BY_KEY)
    r = client.post(f"{API}/investigations", json={"title": "After", "template": t["key"]}, headers=a)
    assert r.status_code == 422
    assert db.query(AuditRecord).filter_by(action="investigation_template.delete", target_id=t["id"]).count() == 1


def test_an_unchanged_update_writes_no_audit(client, db, tokens, auth_header):
    t = _create(client, tokens, auth_header).json()
    r = client.patch(f"{API}/investigations/templates/{t['id']}", json={"priority": "high"}, headers=auth_header(tokens, "admin"))
    assert r.status_code == 200
    assert db.query(AuditRecord).filter_by(action="investigation_template.update").count() == 0


def test_other_organizations_cannot_see_or_use_or_change_them(client, tokens, auth_header, b_headers):
    t = _create(client, tokens, auth_header).json()
    assert [x["key"] for x in client.get(f"{API}/investigations/templates", headers=b_headers).json()] == list(BY_KEY)
    r = client.post(f"{API}/investigations", json={"title": "x", "template": t["key"]}, headers=b_headers)
    assert r.status_code == 422
    assert client.patch(f"{API}/investigations/templates/{t['id']}", json={"name": "y"}, headers=b_headers).status_code == 404
    assert client.delete(f"{API}/investigations/templates/{t['id']}", headers=b_headers).status_code == 404
    # Org B may reuse the same name: names are unique per organization.
    r = client.post(f"{API}/investigations/templates", json=BODY, headers=b_headers)
    assert r.status_code == 201


def test_malformed_org_keys_are_refused_by_validation(client, tokens, auth_header):
    r = client.post(f"{API}/investigations", json={"title": "x", "template": "org:not-an-id"}, headers=auth_header(tokens, "analyst"))
    assert r.status_code == 422


def test_there_is_a_limit_per_organization(client, db, tokens, auth_header, seeded_users):
    from app.models.investigation_workspace import InvestigationTemplateRecord

    org_id = seeded_users["admin"].organization_id
    for i in range(MAX_ORG_TEMPLATES):
        db.add(InvestigationTemplateRecord(organization_id=org_id, name=f"T{i}", description="", priority="normal",
                                           tags=[], purpose="", tasks=[]))
    db.commit()
    r = _create(client, tokens, auth_header)
    assert r.status_code == 409 and "at most" in r.json()["detail"]
