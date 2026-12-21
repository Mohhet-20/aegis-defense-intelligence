"""Batch 4: key judgments and calibration, the case chronology, and collection plans."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.models.audit import AuditRecord
from app.services.judgment_service import score, term_for

API = "/api/v1"


def _case(client, h, **body):
    r = client.post(f"{API}/investigations", json={"title": "Case", **body}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ---- key judgments -----------------------------------------------------------------------------

def test_score_matches_hand_calculation():
    s = score([(90, True), (90, True), (90, False), (10, False), (70, True)])
    assert s["n"] == 5 and s["brier"] == 0.186 and s["base_rate"] == 60.0
    assert s["skill"] == 0.225  # 1 - 0.186 / (0.6 * 0.4)
    assert s["overconfidence"] == 6.0  # stated 86% on the side leaned to, 80% came out that way
    bins = {b["from"]: b for b in s["bins"] if b["n"]}
    assert bins[81]["n"] == 3 and bins[81]["observed"] == 66.7 and bins[1]["observed"] == 0.0
    assert not s["reliable"]
    assert score([])["brier"] is None
    assert term_for(50) == "roughly even chance" and term_for(80) == "very likely" and term_for(3) == "almost no chance"


def test_judgment_lifecycle_revisions_and_resolution(client, db, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    cid = _case(client, h)
    base = f"{API}/investigations/{cid}/judgments"
    r = client.post(base, json={"statement": "The crew will return within a month", "probability": 70, "confidence": "moderate",
                                "resolve_by": (datetime.now(timezone.utc).date() - timedelta(days=1)).isoformat()}, headers=h)
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["term"] == "likely" and j["status"] == "open" and j["overdue"] and len(j["revisions"]) == 1
    r = client.patch(f"{base}/{j['id']}", json={"probability": 85, "reason": "Second sighting"}, headers=h)
    assert r.status_code == 200 and r.json()["term"] == "very likely" and [x["probability"] for x in r.json()["revisions"]] == [70, 85]
    assert client.patch(f"{base}/{j['id']}", json={}, headers=h).status_code == 422
    assert client.post(base, json={"statement": "x", "probability": 100}, headers=h).status_code == 422
    awaiting = client.get(f"{API}/judgments/awaiting", headers=h).json()
    assert [a["id"] for a in awaiting] == [j["id"]] and awaiting[0]["investigation_title"] == "Case"
    r = client.post(f"{base}/{j['id']}/resolve", json={"outcome": True, "note": "They came back on day 12"}, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "resolved" and r.json()["brier"] == 0.0225
    assert client.post(f"{base}/{j['id']}/resolve", json={"outcome": False}, headers=h).status_code == 409
    assert client.patch(f"{base}/{j['id']}", json={"probability": 10}, headers=h).status_code == 409
    w = client.post(base, json={"statement": "Badly worded", "probability": 40}, headers=h).json()
    assert client.post(f"{base}/{w['id']}/withdraw", json={"reason": ""}, headers=h).status_code == 422
    assert client.post(f"{base}/{w['id']}/withdraw", json={"reason": "Overtaken"}, headers=h).json()["status"] == "withdrawn"
    assert client.get(f"{API}/judgments/awaiting", headers=h).json() == []
    assert client.post(base, json={"statement": "x", "probability": 50}, headers=auth_header(tokens, "viewer")).status_code == 403
    actions = {a.action for a in db.query(AuditRecord).filter(AuditRecord.action.like("investigation.judgment_%"))}
    assert actions == {"investigation.judgment_record", "investigation.judgment_revise", "investigation.judgment_resolve",
                       "investigation.judgment_withdraw"}


def test_calibration_per_person_and_confidence(client, tokens, auth_header, seeded_users):
    ha, hi = auth_header(tokens, "analyst"), auth_header(tokens, "investigator")
    cid = _case(client, ha)
    base = f"{API}/investigations/{cid}/judgments"

    def settle(h, p, outcome, conf="moderate"):
        j = client.post(base, json={"statement": f"{p}", "probability": p, "confidence": conf}, headers=h).json()
        client.post(f"{base}/{j['id']}/resolve", json={"outcome": outcome}, headers=ha)

    for p, o in ((90, True), (90, True), (10, False)):
        settle(ha, p, o, "high")
    for p, o in ((95, False), (90, False), (20, True)):
        settle(hi, p, o, "low")
    client.post(base, json={"statement": "still open", "probability": 50}, headers=ha)
    r = client.get(f"{API}/judgments/calibration", headers=ha)
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["organization"]["n"] == 6 and c["open"] == 1 and c["mine"]["n"] == 3
    people = {p["user_id"]: p for p in c["people"]}
    analyst, investigator = seeded_users["analyst"].id, seeded_users["investigator"].id
    assert people[analyst]["brier"] == 0.01 and people[investigator]["overconfidence"] > 80
    assert c["people"][0]["user_id"] == analyst  # best Brier first
    conf = {x["confidence"]: x for x in c["by_confidence"]}
    assert conf["high"]["n"] == 3 and conf["low"]["n"] == 3 and conf["moderate"]["brier"] is None
    assert c["organization"]["bins"][0]["from"] == 1 and "from" in c["organization"]["bins"][0]
    assert client.get(f"{API}/judgments/calibration", headers=auth_header(tokens, "viewer")).status_code == 403


def test_judgments_on_archived_cases_are_read_only(client, db, tokens, auth_header):
    from app.models.investigation import Investigation
    h = auth_header(tokens, "analyst")
    cid = _case(client, h)
    db.get(Investigation, cid).status = "archived"
    db.commit()
    assert client.post(f"{API}/investigations/{cid}/judgments", json={"statement": "x", "probability": 50}, headers=h).status_code == 409


# ---- chronology --------------------------------------------------------------------------------

def test_chronology_orders_entries_and_finds_conflicts_gaps_and_inferences(client, db, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    cid = _case(client, h)
    base = f"{API}/investigations/{cid}/chronology"

    def add(**body):
        r = client.post(base, json=body, headers=h)
        assert r.status_code == 201, r.text
        return r.json()

    add(title="Van seen at gate", starts_at="2026-03-01T22:00:00Z", certainty="confirmed", actors=["Red van", "K. Mensah"], location="North Gate")
    add(title="Mensah at the depot", starts_at="2026-03-01T21:30:00Z", ends_at="2026-03-01T22:30:00Z", certainty="reported",
        actors=["k. mensah "], location="East Depot")
    add(title="Fence cut", starts_at="2026-03-03T02:00:00Z", certainty="inferred", location="North Gate")
    body = add(title="Alarm", starts_at="2026-03-03T03:00:00Z", certainty="confirmed", actors=["Red van"], location="north gate")
    assert [e["title"] for e in body["entries"]] == ["Mensah at the depot", "Van seen at gate", "Fence cut", "Alarm"]
    assert body["entries"][0]["actors"] == ["k. mensah"]
    assert len(body["conflicts"]) == 1
    c = body["conflicts"][0]
    assert c["kind"] == "tension" and set(c["locations"]) == {"North Gate", "East Depot"}
    fence = next(e["id"] for e in body["entries"] if e["title"] == "Fence cut")
    assert body["unsupported"] == [fence]
    assert body["gaps"][0]["hours"] == 27.5  # 22:30 on the 1st to 02:00 on the 3rd
    assert body["span"]["from"].startswith("2026-03-01T21:30")
    depot = next(e["id"] for e in body["entries"] if e["title"] == "Mensah at the depot")
    r = client.patch(f"{base}/{depot}", json={"certainty": "confirmed"}, headers=h).json()
    assert r["conflicts"][0]["kind"] == "contradiction"
    r = client.patch(f"{base}/{depot}", json={"starts_at": "2026-03-01T23:00:00Z", "ends_at": "2026-03-01T23:30:00Z"}, headers=h).json()
    assert r["conflicts"] == []
    assert client.post(base, json={"title": "x", "starts_at": "2026-03-02T00:00:00Z", "ends_at": "2026-03-01T00:00:00Z"}, headers=h).status_code == 422
    assert client.post(base, json={"title": "x", "starts_at": "2026-03-02T00:00:00Z", "certainty": "rumour"}, headers=h).status_code == 422
    r = client.delete(f"{base}/{fence}", headers=h)
    assert r.status_code == 200 and r.json()["unsupported"] == []
    assert client.get(base, headers=auth_header(tokens, "viewer")).status_code == 200
    assert client.post(base, json={"title": "x", "starts_at": "2026-03-02T00:00:00Z"}, headers=auth_header(tokens, "viewer")).status_code == 403
    assert db.query(AuditRecord).filter(AuditRecord.action.like("investigation.chronology_%")).count() == 7


def test_chronology_evidence_must_be_on_the_case(client, db, org, tokens, auth_header):
    from app.models.evidence import Evidence
    h = auth_header(tokens, "analyst")
    cid = _case(client, h)
    on, off = (Evidence(organization_id=org.id, evidence_type="note", title=t, content="x") for t in ("Gate log", "Elsewhere"))
    db.add_all([on, off])
    db.commit()
    client.post(f"{API}/investigations/{cid}/links", json={"record_type": "evidence", "record_id": on.id}, headers=h)
    base = f"{API}/investigations/{cid}/chronology"
    r = client.post(base, json={"title": "x", "starts_at": "2026-03-02T00:00:00Z", "evidence_id": off.id}, headers=h)
    assert r.status_code == 422
    r = client.post(base, json={"title": "x", "starts_at": "2026-03-02T00:00:00Z", "evidence_id": on.id, "certainty": "inferred"}, headers=h)
    assert r.json()["entries"][0]["evidence_title"] == "Gate log" and r.json()["unsupported"] == []


# ---- collection plan ---------------------------------------------------------------------------

def test_collection_plan_matrix_and_requirement_summary(client, db, tokens, auth_header, seeded_users):
    h = auth_header(tokens, "analyst")
    r1 = client.post(f"{API}/requirements", json={"question": "Who?", "priority": 1}, headers=h).json()
    r2 = client.post(f"{API}/requirements", json={"question": "Where?", "priority": 2}, headers=h).json()
    cid = _case(client, h)
    t = client.post(f"{API}/collection", json={"requirement_id": r1["id"], "title": "Interview the guard", "source_type": "human",
                                               "assigned_user_id": seeded_users["investigator"].id,
                                               "due_date": (datetime.now(timezone.utc).date() - timedelta(days=1)).isoformat(), "investigation_id": cid}, headers=h)
    assert t.status_code == 201, t.text
    task = t.json()
    assert task["status"] == "tasked" and task["overdue"] and task["assignee_name"] and task["requirement_code"] == "PIR-1"
    client.post(f"{API}/collection", json={"requirement_id": r1["id"], "title": "Pull gate CCTV", "source_type": "imagery"}, headers=h)
    assert client.post(f"{API}/collection", json={"requirement_id": r1["id"], "title": "x", "source_type": "rumour"}, headers=h).status_code == 422
    assert client.post(f"{API}/collection", json={"requirement_id": r1["id"], "title": "x", "source_type": "human",
                                                  "assigned_user_id": seeded_users["viewer"].id}, headers=h).status_code == 422
    m = client.get(f"{API}/collection", headers=h).json()
    rows = {row["code"]: row for row in m["rows"]}
    assert rows["PIR-1"]["cells"]["human"] == {"active": 1, "reported": 0} and rows["PIR-1"]["overdue"] == 1
    assert rows["PIR-2"]["uncovered"] and m["uncovered"] == 1 and set(m["used_sources"]) == {"human", "imagery"}
    assert client.patch(f"{API}/collection/{task['id']}", json={"status": "reported"}, headers=h).status_code == 422
    r = client.patch(f"{API}/collection/{task['id']}", json={"status": "reported", "result": "Guard saw the van"}, headers=h)
    assert r.status_code == 200 and not r.json()["overdue"]
    mine = client.get(f"{API}/collection", headers=auth_header(tokens, "investigator")).json()["mine"]
    assert mine == []
    req = next(x for x in client.get(f"{API}/requirements", headers=h).json() if x["code"] == "PIR-1")
    assert req["collection"] == {"total": 2, "active": 1, "reported": 1}
    assert [x["title"] for x in client.get(f"{API}/collection/requirements/{r1['id']}", headers=h).json()] == ["Interview the guard", "Pull gate CCTV"]
    client.patch(f"{API}/requirements/{r2['id']}", json={"status": "closed"}, headers=h)
    assert client.post(f"{API}/collection", json={"requirement_id": r2["id"], "title": "x", "source_type": "human"}, headers=h).status_code == 409
    assert client.delete(f"{API}/requirements/{r1['id']}", headers=h).status_code == 204
    assert client.get(f"{API}/collection", headers=h).json()["rows"] == []
    assert client.post(f"{API}/collection", json={"requirement_id": r2["id"], "title": "x", "source_type": "human"},
                       headers=auth_header(tokens, "viewer")).status_code == 403
    assert db.query(AuditRecord).filter(AuditRecord.action.like("requirement.collection_%")).count() == 3


def test_collection_task_case_must_be_visible(client, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    secret = _case(client, auth_header(tokens, "admin"), is_restricted=True)
    rid = client.post(f"{API}/requirements", json={"question": "Who?", "priority": 1}, headers=h).json()["id"]
    r = client.post(f"{API}/collection", json={"requirement_id": rid, "title": "x", "source_type": "human", "investigation_id": secret}, headers=h)
    assert r.status_code == 404


def test_briefing_includes_judgments_and_chronology(client, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    cid = _case(client, h)
    client.post(f"{API}/investigations/{cid}/judgments", json={"statement": "The crew will return.", "probability": 70}, headers=h)
    client.post(f"{API}/investigations/{cid}/chronology", json={"title": "Van seen", "starts_at": "2026-03-01T22:00:00Z",
                                                                 "location": "North Gate", "certainty": "confirmed"}, headers=h)
    b = client.get(f"{API}/investigations/{cid}/briefing", headers=h).json()
    sections = {s["key"]: s["lines"] for s in b["sections"]}
    assert sections["judgments"] == ["We judge it likely (70%, moderate confidence) that the crew will return."]
    assert sections["chronology"] == ["2026-03-01 22:00 UTC: Van seen (North Gate) [confirmed]"]
