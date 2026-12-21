"""Batch 3: indicators & warnings, intelligence requirements, case briefing with redaction, comparison."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.models.audit import AuditRecord
from app.models.warning_intel import WarningIndicatorEvent

API = "/api/v1"


def _case(client, h, **body):
    r = client.post(f"{API}/investigations", json={"title": "Case", **body}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


# ---- indicators & warnings ---------------------------------------------------------------------

def test_warning_level_is_the_weighted_share_of_indicators_seen(client, db, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    p = client.post(f"{API}/warnings", json={"title": "Perimeter probing", "description": "Coordinated tests of the fence"}, headers=h)
    assert p.status_code == 201, p.text
    pid = p.json()["id"]
    assert p.json()["level"] == "low" and p.json()["percent"] == 0
    base = f"{API}/warnings/{pid}/indicators"
    d = client.post(base, json={"title": "Drone overflights", "weight": 3}, headers=h).json()
    d = client.post(base, json={"title": "Fence cuts", "weight": 2, "status": "possible"}, headers=h).json()
    d = client.post(base, json={"title": "Unknown vehicles", "weight": 1}, headers=h).json()
    ids = {i["title"]: i["id"] for i in d["indicators"]}
    assert d["percent"] == round(100 * 1 / 6)  # 2 x 0.5 of 6
    assert d["level"] == "low" and d["counts"]["possible"] == 1
    assert [e["note"] for e in d["events"]] == ["Added with this status"]
    r = client.put(f"{base}/{ids['Drone overflights']}/status", json={"status": "observed", "note": "Two sightings"}, headers=h)
    assert r.status_code == 200 and r.json()["percent"] == round(100 * 4 / 6) and r.json()["level"] == "high"
    assert r.json()["trend"] == round(100 * 4 / 6)  # nothing existed a week ago
    r = client.put(f"{base}/{ids['Fence cuts']}/status", json={"status": "confirmed"}, headers=h).json()
    assert r["percent"] == round(100 * 5 / 6) and r["level"] == "critical"
    assert r["events"][0]["to_status"] == "confirmed" and r["events"][0]["user_name"]
    assert client.put(f"{base}/{ids['Fence cuts']}/status", json={"status": "maybe"}, headers=h).status_code == 422
    assert client.post(base, json={"title": "x", "weight": 5}, headers=h).status_code == 422
    listing = client.get(f"{API}/warnings", headers=auth_header(tokens, "viewer")).json()
    assert listing[0]["id"] == pid and listing[0]["level"] == "critical"
    assert client.post(f"{API}/warnings", json={"title": "x"}, headers=auth_header(tokens, "viewer")).status_code == 403
    assert db.query(AuditRecord).filter(AuditRecord.action.like("warning.%")).count() == 6


def test_a_confirmed_critical_indicator_lifts_the_level_to_high(client, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    pid = client.post(f"{API}/warnings", json={"title": "P"}, headers=h).json()["id"]
    base = f"{API}/warnings/{pid}/indicators"
    for n in range(4):
        client.post(base, json={"title": f"minor {n}", "weight": 3}, headers=h)
    d = client.post(base, json={"title": "key", "weight": 3, "status": "confirmed"}, headers=h).json()
    assert d["percent"] == 20 and d["level"] == "high"


def test_trend_compares_with_a_week_ago(client, db, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    pid = client.post(f"{API}/warnings", json={"title": "P"}, headers=h).json()["id"]
    d = client.post(f"{API}/warnings/{pid}/indicators", json={"title": "A", "weight": 2, "status": "observed"}, headers=h).json()
    iid = d["indicators"][0]["id"]
    from app.models.warning_intel import WarningIndicator
    old = datetime.now(timezone.utc) - timedelta(days=10)
    db.query(WarningIndicator).filter_by(id=iid).update({"created_at": old})
    db.query(WarningIndicatorEvent).filter_by(indicator_id=iid).update({"created_at": old})
    db.commit()
    r = client.put(f"{API}/warnings/{pid}/indicators/{iid}/status", json={"status": "not_observed"}, headers=h).json()
    assert r["percent"] == 0 and r["trend"] == -100


def test_indicator_case_link_hides_cases_the_reader_cannot_open(client, tokens, auth_header):
    admin, h = auth_header(tokens, "admin"), auth_header(tokens, "analyst")
    secret = _case(client, admin, is_restricted=True)["id"]
    pid = client.post(f"{API}/warnings", json={"title": "P"}, headers=admin).json()["id"]
    client.post(f"{API}/warnings/{pid}/indicators", json={"title": "A", "investigation_id": secret}, headers=admin)
    seen = client.get(f"{API}/warnings/{pid}", headers=h).json()["indicators"][0]
    assert seen["investigation_id"] is None and seen["investigation_hidden"] is True
    assert client.post(f"{API}/warnings/{pid}/indicators", json={"title": "B", "investigation_id": secret}, headers=h).status_code == 404
    assert client.delete(f"{API}/warnings/{pid}", headers=h).status_code == 204
    assert client.get(f"{API}/warnings/{pid}", headers=h).status_code == 404


def test_warnings_are_organization_scoped(client, tokens, auth_header, b_headers):
    pid = client.post(f"{API}/warnings", json={"title": "P"}, headers=auth_header(tokens, "analyst")).json()["id"]
    assert client.get(f"{API}/warnings/{pid}", headers=b_headers).status_code == 404
    assert client.get(f"{API}/warnings", headers=b_headers).json() == []


# ---- requirements ------------------------------------------------------------------------------

def test_requirements_codes_links_answer_and_overdue(client, db, tokens, auth_header, seeded_users):
    h = auth_header(tokens, "analyst")
    a = client.post(f"{API}/requirements", json={"question": "Who is probing the fence?", "priority": 1,
                                                 "ltiov": (datetime.now(timezone.utc).date() - timedelta(days=1)).isoformat(),
                                                 "owner_user_id": seeded_users["analyst"].id}, headers=h)
    assert a.status_code == 201, a.text
    a = a.json()
    assert a["code"] == "PIR-1" and a["overdue"] is True and a["owner_name"]
    b = client.post(f"{API}/requirements", json={"question": "Are drones involved?", "priority": 3}, headers=h).json()
    assert b["code"] == "PIR-2"
    assert client.post(f"{API}/requirements", json={"code": "PIR-2", "question": "x"}, headers=h).status_code == 409
    assert client.post(f"{API}/requirements", json={"question": "x", "priority": 4}, headers=h).status_code == 422
    assert client.post(f"{API}/requirements", json={"question": "x", "owner_user_id": seeded_users["viewer"].id}, headers=h).status_code == 422
    cid = _case(client, h, title="Fence case")["id"]
    r = client.post(f"{API}/requirements/{a['id']}/links", json={"investigation_id": cid}, headers=h)
    assert r.status_code == 201 and r.json()["cases"][0]["title"] == "Fence case"
    assert client.post(f"{API}/requirements/{a['id']}/links", json={"investigation_id": cid}, headers=h).status_code == 409
    assert [x["code"] for x in client.get(f"{API}/investigations/{cid}/requirements", headers=h).json()] == ["PIR-1"]
    # answering needs an answer
    assert client.patch(f"{API}/requirements/{a['id']}", json={"status": "answered"}, headers=h).status_code == 422
    r = client.patch(f"{API}/requirements/{a['id']}", json={"status": "answered", "answer": "A local group"}, headers=h).json()
    assert r["status"] == "answered" and r["overdue"] is False
    listing = client.get(f"{API}/requirements", headers=auth_header(tokens, "viewer")).json()
    assert [x["code"] for x in listing] == ["PIR-2", "PIR-1"]  # open first
    assert [x["code"] for x in client.get(f"{API}/requirements?status=answered", headers=h).json()] == ["PIR-1"]
    assert client.delete(f"{API}/requirements/{a['id']}/links/{cid}", headers=h).json()["cases"] == []
    assert client.delete(f"{API}/requirements/{b['id']}", headers=h).status_code == 204
    assert db.query(AuditRecord).filter(AuditRecord.action.like("requirement.%")).count() >= 6


def test_requirement_links_to_restricted_cases_are_counted_not_shown(client, tokens, auth_header):
    admin, h = auth_header(tokens, "admin"), auth_header(tokens, "analyst")
    secret = _case(client, admin, is_restricted=True)["id"]
    rid = client.post(f"{API}/requirements", json={"question": "Q"}, headers=admin).json()["id"]
    client.post(f"{API}/requirements/{rid}/links", json={"investigation_id": secret}, headers=admin)
    r = client.get(f"{API}/requirements", headers=h).json()[0]
    assert r["cases"] == [] and r["hidden_cases"] == 1
    assert client.post(f"{API}/requirements/{rid}/links", json={"investigation_id": secret}, headers=h).status_code == 404


# ---- briefing and redaction --------------------------------------------------------------------

def test_briefing_collects_the_case_record(client, tokens, auth_header, seeded_users):
    h = auth_header(tokens, "analyst")
    cid = _case(client, h, title="Gate breach", description="Contact analyst@test.example.com or +44 20 7946 0958.",
                assigned_user_id=seeded_users["analyst"].id)["id"]
    client.post(f"{API}/investigations/{cid}/tasks", json={"title": "Pull CCTV"}, headers=h)
    client.post(f"{API}/investigations/{cid}/assumptions", json={"statement": "Clock is right"}, headers=h)
    client.post(f"{API}/investigations/{cid}/decisions", json={"title": "Scope", "decision": "Gate 3 only"}, headers=h)
    hyp = client.post(f"{API}/investigations/{cid}/ach/hypotheses", json={"title": "Insider"}, headers=h).json()
    client.post(f"{API}/investigations/{cid}/ach/hypotheses", json={"title": "Outsider"}, headers=h)
    rid = client.post(f"{API}/requirements", json={"question": "Who?"}, headers=h).json()["id"]
    client.post(f"{API}/requirements/{rid}/links", json={"investigation_id": cid}, headers=h)
    assert hyp
    b = client.get(f"{API}/investigations/{cid}/briefing", headers=auth_header(tokens, "viewer"))
    assert b.status_code == 200, b.text
    b = b.json()
    keys = [s["key"] for s in b["sections"]]
    assert keys[0] == "bluf" and {"context", "hypotheses", "assumptions", "decisions", "tasks", "requirements"} <= set(keys)
    assert "## Decisions in force" in b["markdown"] and "Gate 3 only" in b["markdown"]
    assert "owner Demo Analyst" in b["sections"][0]["lines"][0] or "owner analyst" in b["sections"][0]["lines"][0].lower()


def test_redaction_preview_and_audited_export(client, db, tokens, auth_header, seeded_users):
    h = auth_header(tokens, "analyst")
    cid = _case(client, h, title="Gate breach", assigned_user_id=seeded_users["analyst"].id,
                description="Mail analyst@test.example.com, call +44 20 7946 0958, seen at 51.50135, -0.14189 near Depot Nine.")["id"]
    url = f"{API}/investigations/{cid}/briefing/redact"
    r = client.post(url, json={"categories": ["email", "phone", "coordinates", "person"], "terms": ["Depot Nine"]}, headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    counts = {c["category"]: c["count"] for c in body["counts"]}
    assert counts["email"] == 1 and counts["phone"] == 1 and counts["coordinates"] == 1 and counts["term"] == 1
    assert counts["person"] >= 1  # the owner's name in the BLUF
    text = body["redacted_text"]
    assert "analyst@test.example.com" not in text and "Depot Nine" not in text and "[REDACTED EMAIL]" in text
    joined = "".join(p["text"] for p in body["pieces"])
    assert joined.startswith("# Gate breach") and "analyst@test.example.com" in joined  # pieces rebuild the original
    assert db.query(AuditRecord).filter_by(action="investigation.briefing_export").count() == 0
    assert client.post(url, json={"categories": ["nonsense"]}, headers=h).status_code == 422
    # export: audited with counts only; viewers cannot export
    assert client.post(url, json={"categories": ["email"], "export": True}, headers=auth_header(tokens, "viewer")).status_code == 403
    assert client.post(url, json={"categories": ["email"], "export": True}, headers=h).status_code == 200
    rec = db.query(AuditRecord).filter_by(action="investigation.briefing_export").one()
    assert rec.context_metadata == {"redactions": {"email": 1}}


# ---- comparison --------------------------------------------------------------------------------

def test_compare_lists_cases_and_what_they_share(client, db, org, tokens, auth_header, seeded_users):
    from app.models.evidence import Evidence
    h = auth_header(tokens, "analyst")
    a = _case(client, h, title="A", tags=["gate", "night"], assigned_user_id=seeded_users["analyst"].id)["id"]
    b = _case(client, h, title="B", tags=["gate"], assigned_user_id=seeded_users["analyst"].id)["id"]
    ev = Evidence(organization_id=org.id, evidence_type="note", title="Badge log", content="x")
    db.add(ev)
    db.commit()
    for cid in (a, b):
        client.post(f"{API}/investigations/{cid}/links", json={"record_type": "evidence", "record_id": ev.id}, headers=h)
    r = client.get(f"{API}/investigations/compare?ids={a},{b}", headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert [c["title"] for c in body["cases"]] == ["A", "B"]
    assert body["shared"]["tags"] == ["gate"]
    assert [e["title"] for e in body["shared"]["evidence"]] == ["Badge log"]
    assert [p["id"] for p in body["shared"]["people"]] == [seeded_users["analyst"].id]
    assert client.get(f"{API}/investigations/compare?ids={a}", headers=h).status_code == 422
    assert client.get(f"{API}/investigations/compare?ids={a},{a}", headers=h).status_code == 422
    secret = _case(client, auth_header(tokens, "admin"), is_restricted=True)["id"]
    assert client.get(f"{API}/investigations/compare?ids={a},{secret}", headers=h).status_code == 404
