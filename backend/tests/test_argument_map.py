"""Batch 9: argument maps (standing, verdicts, flags) and pattern-of-life grids."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.models.audit import AuditRecord
from app.models.evidence import Evidence
from app.services.argument_map_service import analyse

API = "/api/v1"


def _case(client, h, title="Case"):
    r = client.post(f"{API}/investigations", json={"title": title}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_standing_and_verdicts():
    n = lambda i, p, k: {"id": i, "parent_id": p, "kind": k}  # noqa: E731
    nodes = [n("c", None, "claim"), n("r1", "c", "reason"), n("o1", "c", "objection"), n("b1", "o1", "rebuttal"),
             n("o2", "r1", "objection"), n("e1", "r1", "evidence"), n("c2", None, "claim"), n("o3", "c2", "objection")]
    a = analyse(nodes)
    # o1 is rebutted so it falls; o2 stands, so r1 falls
    assert a["standing"]["o1"] is False and a["standing"]["b1"] is True and a["standing"]["o2"] is True and a["standing"]["r1"] is False
    v = {c["id"]: c for c in a["claims"]}
    assert v["c"]["verdict"] == "unsupported" and v["c"]["unanswered_objections"] == ["o2"] and v["c"]["ungrounded_reasons"] == []
    assert v["c2"]["verdict"] == "challenged"
    a = analyse(nodes[:2] + nodes[2:4])  # r1 without its objection or evidence
    assert {c["id"]: c for c in a["claims"]}["c"]["verdict"] == "supported" and a["claims"][0]["ungrounded_reasons"] == ["r1"]


def test_argument_map_api(client, db, org, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    cid = _case(client, h)
    base = f"{API}/investigations/{cid}/argument-map"
    post = lambda **b: client.post(base, json=b, headers=h)  # noqa: E731
    m = post(kind="claim", text="An insider opened the gate").json()
    claim = m["nodes"][0]["id"]
    assert m["claims"][0]["verdict"] == "unsupported"
    assert post(kind="reason", text="x").status_code == 422          # a reason needs a parent
    assert post(kind="rebuttal", parent_id=claim, text="x").status_code == 422
    reason = [x for x in post(kind="reason", parent_id=claim, text="Badge used at 02:10", strength=3).json()["nodes"] if x["kind"] == "reason"][0]["id"]
    e = Evidence(organization_id=org.id, evidence_type="note", title="Badge log", content="x", source_reliability="B", info_credibility="2")
    db.add(e)
    db.commit()
    assert post(kind="evidence", parent_id=reason).status_code == 422  # no evidence chosen
    m = post(kind="evidence", parent_id=reason, evidence_id=e.id).json()
    ev = [x for x in m["nodes"] if x["kind"] == "evidence"][0]
    assert ev["evidence_title"] == "Badge log" and ev["evidence_grade"] == "B2" and m["claims"][0]["verdict"] == "supported"
    obj = [x for x in post(kind="objection", parent_id=claim, text="Badges are shared on night shift").json()["nodes"] if x["kind"] == "objection"][0]["id"]
    m = client.get(base, headers=h).json()
    assert m["claims"][0]["verdict"] == "contested" and m["claims"][0]["unanswered_objections"] == [obj]
    m = post(kind="rebuttal", parent_id=obj, text="Only two badges were active").json()
    assert m["claims"][0]["verdict"] == "supported" and m["claims"][0]["unanswered_objections"] == []
    m = client.patch(f"{base}/{reason}", json={"text": "Badge 114 used at 02:10"}, headers=h).json()
    assert any(x["text"] == "Badge 114 used at 02:10" for x in m["nodes"])
    assert post(kind="claim", text="v").status_code == 201
    assert client.post(base, json={"kind": "claim", "text": "v"}, headers=auth_header(tokens, "viewer")).status_code == 403
    m = client.delete(f"{base}/{claim}", headers=h).json()
    assert [x["text"] for x in m["nodes"]] == ["v"]  # the whole first tree went
    assert db.query(AuditRecord).filter(AuditRecord.action == "investigation.argument_delete").one().context_metadata["removed"] == 5


def test_pattern_of_life_case_and_actor(client, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    a = _case(client, h, "Gate")
    b = _case(client, h, "Depot")
    monday = datetime(2026, 3, 2, 22, 15, tzinfo=timezone.utc)  # a Monday
    for i in range(10):
        client.post(f"{API}/investigations/{a}/chronology", json={"title": f"Van {i}", "starts_at": (monday + timedelta(days=7 * i)).isoformat(),
                                                                  "actors": ["Red Van"], "certainty": "reported"}, headers=h)
    client.post(f"{API}/investigations/{a}/chronology", json={"title": "Van at noon", "starts_at": "2026-03-04T12:00:00Z", "actors": ["red van"]}, headers=h)
    client.post(f"{API}/investigations/{b}/chronology", json={"title": "Depot van", "starts_at": "2026-03-07T22:30:00Z", "actors": ["Red Van"]}, headers=h)
    client.post(f"{API}/investigations/{a}/chronology", json={"title": "Guard", "starts_at": "2026-03-03T08:00:00Z", "actors": ["Guard"]}, headers=h)
    p = client.get(f"{API}/investigations/{a}/pattern-of-life", headers=h).json()
    assert p["total"] == 12 and p["grid"][0][22] == 10 and p["peak"]["day"] == "Mon" and p["peak"]["hour"] == 22
    assert {o["title"] for o in p["off_pattern"]} == {"Van at noon", "Guard"} and p["actors"][0] == "Red Van"
    assert p["quiet"]["hours"] >= 9
    p = client.get(f"{API}/investigations/{a}/pattern-of-life", params={"actor": "red van"}, headers=h).json()
    assert p["total"] == 11
    p = client.get(f"{API}/investigations/{a}/pattern-of-life", params={"tz_offset": 120}, headers=h).json()
    assert p["grid"][1][0] == 10  # 22:15 UTC is 00:15 the next day at UTC+2
    p = client.get(f"{API}/actors/pattern-of-life", params={"name": "RED VAN"}, headers=auth_header(tokens, "viewer")).json()
    assert p["total"] == 12 and p["cases"] == 2 and p["grid"][5][22] == 1
    assert client.get(f"{API}/actors/pattern-of-life", params={"name": " "}, headers=h).status_code == 422
    assert client.get(f"{API}/investigations/{a}/pattern-of-life", params={"tz_offset": 900}, headers=h).status_code == 422
