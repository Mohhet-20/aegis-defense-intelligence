"""Batch 7: pre-mortem (causes rated, mitigated and watched on an I&W board) and alternative futures matrices."""
from __future__ import annotations

from app.models.audit import AuditRecord
from app.models.warning_intel import WarningIndicator
from app.services.foresight_service import premortem_summary, quadrant_of

API = "/api/v1"


def _case(client, h, **body):
    r = client.post(f"{API}/investigations", json={"title": "Case", **body}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_summary_and_quadrants():
    causes = [{"status": "open", "likelihood": 3, "impact": 3, "risk": 9, "mitigation": "", "category": "source", "indicator_id": None},
              {"status": "open", "likelihood": 2, "impact": 3, "risk": 6, "mitigation": "Second source", "category": "source", "indicator_id": "i"},
              {"status": "open", "likelihood": 1, "impact": 1, "risk": 1, "mitigation": "", "category": "bias", "indicator_id": None},
              {"status": "mitigated", "likelihood": 3, "impact": 3, "risk": 9, "mitigation": "x", "category": "events", "indicator_id": None}]
    s = premortem_summary(causes)
    assert s["grid"][2][2] == 1 and s["grid"][1][2] == 1 and s["grid"][0][0] == 1 and sum(map(sum, s["grid"])) == 3
    assert (s["open"], s["mitigated"], s["high"], s["unmitigated_high"], s["watched"]) == (3, 1, 2, 1, 1)
    assert s["categories"][0] == {"category": "source", "count": 2}
    assert [quadrant_of(10, 10), quadrant_of(-1, 5), quadrant_of(-5, -5), quadrant_of(0, -1)] == ["high_high", "low_high", "low_low", "high_low"]


def test_premortem_causes_and_watch(client, db, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    cid = _case(client, h)
    r = client.post(f"{API}/investigations/{cid}/premortem", json={"text": "The tip was planted", "category": "deception", "likelihood": 2, "impact": 3}, headers=h)
    assert r.status_code == 201, r.text
    c = r.json()["causes"][0]
    assert c["risk"] == 6 and r.json()["summary"]["unmitigated_high"] == 1
    low = client.post(f"{API}/investigations/{cid}/premortem", json={"text": "Clock skew", "likelihood": 1, "impact": 1}, headers=h).json()
    assert [x["text"] for x in low["causes"]] == ["The tip was planted", "Clock skew"]  # by risk
    assert client.post(f"{API}/investigations/{cid}/premortem", json={"text": "x", "likelihood": 4}, headers=h).status_code == 422
    assert client.patch(f"{API}/investigations/{cid}/premortem/{c['id']}", json={"status": "mitigated"}, headers=h).status_code == 422
    pid = client.post(f"{API}/warnings", json={"title": "Probing"}, headers=h).json()["id"]
    assert client.post(f"{API}/investigations/{cid}/premortem/{c['id']}/watch", json={"problem_id": pid}, headers=h).status_code == 422  # no signpost
    client.patch(f"{API}/investigations/{cid}/premortem/{c['id']}", json={"signpost": "Second tip from the same number", "mitigation": "Seek a second source"}, headers=h)
    r = client.post(f"{API}/investigations/{cid}/premortem/{c['id']}/watch", json={"problem_id": pid, "weight": 3}, headers=h)
    assert r.status_code == 200, r.text
    w = [x for x in r.json()["causes"] if x["id"] == c["id"]][0]
    assert w["indicator"]["problem_id"] == pid and w["indicator"]["status"] == "not_observed" and r.json()["summary"]["watched"] == 1
    ind = db.get(WarningIndicator, w["indicator_id"])
    assert ind.title == "Second tip from the same number" and ind.investigation_id == cid and ind.weight == 3
    assert client.post(f"{API}/investigations/{cid}/premortem/{c['id']}/watch", json={"problem_id": pid}, headers=h).status_code == 409
    r = client.patch(f"{API}/investigations/{cid}/premortem/{c['id']}", json={"status": "mitigated"}, headers=h)
    assert r.json()["summary"]["mitigated"] == 1 and r.json()["summary"]["unmitigated_high"] == 0
    assert client.post(f"{API}/investigations/{cid}/premortem", json={"text": "v"}, headers=auth_header(tokens, "viewer")).status_code == 403
    r = client.delete(f"{API}/investigations/{cid}/premortem/{low['causes'][1]['id']}", headers=h)
    assert len(r.json()["causes"]) == 1
    actions = {a.action for a in db.query(AuditRecord).filter(AuditRecord.action.like("foresight.%"))}
    assert {"foresight.cause_add", "foresight.cause_update", "foresight.cause_watch", "foresight.cause_delete"} <= actions


def test_scenario_matrix_and_trajectory(client, db, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    cid = _case(client, h)
    body = {"focal_question": "What will the probing become?", "x": {"name": "Intent", "low": "Opportunistic", "high": "Directed"},
            "y": {"name": "Capability", "low": "Crude", "high": "Capable"},
            "quadrants": {"high_high": {"title": "Prepared attack", "narrative": "A directed, capable actor.", "signposts": ["Repeat visits", " "]}}}
    r = client.post(f"{API}/investigations/{cid}/scenarios", json=body, headers=h)
    assert r.status_code == 201, r.text
    m = r.json()
    assert m["quadrants"]["high_high"]["signposts"] == ["Repeat visits"] and m["quadrants"]["low_low"]["title"] == "" and m["current"] is None
    same = {**body, "y": {"name": "intent", "low": "a", "high": "b"}}
    assert client.post(f"{API}/investigations/{cid}/scenarios", json=same, headers=h).status_code == 422
    mid = m["id"]
    assert client.post(f"{API}/investigations/{cid}/scenarios/{mid}/position", json={"x": -40, "y": 20, "note": ""}, headers=h).status_code == 422
    assert client.post(f"{API}/investigations/{cid}/scenarios/{mid}/position", json={"x": 120, "y": 0, "note": "n"}, headers=h).status_code == 422
    r = client.post(f"{API}/investigations/{cid}/scenarios/{mid}/position", json={"x": -40, "y": 20, "note": "Single visit"}, headers=h).json()
    assert r["current"] == "low_high" and r["drift"] is None and r["trajectory"][0]["by_name"]
    r = client.post(f"{API}/investigations/{cid}/scenarios/{mid}/position", json={"x": 20, "y": 50, "note": "Second, planned visit"}, headers=h).json()
    assert r["current"] == "high_high" and r["drift"] == {"distance": 67, "from_quadrant": "low_high", "to_quadrant": "high_high", "crossed": True}
    r = client.patch(f"{API}/investigations/{cid}/scenarios/{mid}", json={"quadrants": {"low_low": {"title": "Nuisance"}}}, headers=h).json()
    assert r["quadrants"]["low_low"]["title"] == "Nuisance" and r["quadrants"]["high_high"]["title"] == "Prepared attack"
    assert [x["id"] for x in client.get(f"{API}/investigations/{cid}/scenarios", headers=auth_header(tokens, "viewer")).json()] == [mid]
    assert client.delete(f"{API}/investigations/{cid}/scenarios/{mid}", headers=auth_header(tokens, "viewer")).status_code == 403
    assert client.delete(f"{API}/investigations/{cid}/scenarios/{mid}", headers=h).status_code == 204
    assert client.get(f"{API}/investigations/{cid}/scenarios", headers=h).json() == []
    assert db.query(AuditRecord).filter(AuditRecord.action == "foresight.matrix_position").count() == 2
