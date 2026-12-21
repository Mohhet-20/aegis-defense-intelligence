"""Batch 8: Bayesian evidence ledgers on key judgments; reporting chains and circular reporting."""
from __future__ import annotations

from app.models.audit import AuditRecord
from app.models.evidence import Evidence
from app.services.bayes_service import chain

API = "/api/v1"


def _case(client, h):
    r = client.post(f"{API}/investigations", json={"title": "Case"}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _ev(db, org, title, cred=None, **kw):
    e = Evidence(organization_id=org.id, evidence_type="note", title=title, content="x", info_credibility=cred, **kw)
    db.add(e)
    db.commit()
    return e


def test_chain_math():
    steps = chain(50, [(80, 20), (50, 50), (30, 60)])
    assert [s["after"] for s in steps] == [80.0, 80.0, 66.7]
    assert [s["direction"] for s in steps] == ["supports", "neutral", "undermines"] and steps[1]["non_diagnostic"]
    assert chain(50, [(55, 50)])[0]["non_diagnostic"] is True  # LR 1.1


def test_bayes_ledger_gap_and_lifecycle(client, db, org, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    cid = _case(client, h)
    j = client.post(f"{API}/investigations/{cid}/judgments", json={"statement": "They will return", "probability": 40}, headers=h).json()
    base = f"{API}/investigations/{cid}/judgments/{j['id']}/bayes"
    empty = client.get(base, headers=h).json()
    assert empty["prior"] == 40 and empty["implied"] == 40 and empty["gap_flag"] is False and empty["entries"] == []
    e = _ev(db, org, "Gate sighting")
    r = client.post(base, json={"evidence_id": e.id, "p_if_true": 90, "p_if_false": 15}, headers=h)
    assert r.status_code == 201, r.text
    led = r.json()
    assert led["entries"][0]["label"] == "Gate sighting" and led["entries"][0]["lr"] == 6.0
    assert led["implied"] == 80.0 and led["gap"] == 40.0 and led["gap_flag"] is True and led["most_diagnostic"] == led["entries"][0]["id"]
    led = client.post(base, json={"label": "Weather report", "p_if_true": 50, "p_if_false": 48}, headers=h).json()
    assert led["non_diagnostic"] == 1 and led["entries"][1]["direction"] == "neutral"
    assert client.post(base, json={"p_if_true": 50, "p_if_false": 50}, headers=h).status_code == 422  # nothing named
    assert client.post(base, json={"label": "x", "p_if_true": 0, "p_if_false": 50}, headers=h).status_code == 422
    assert client.post(base, json={"label": "x", "p_if_true": 50, "p_if_false": 50}, headers=auth_header(tokens, "viewer")).status_code == 403
    # revising the stated probability closes the gap
    client.patch(f"{API}/investigations/{cid}/judgments/{j['id']}", json={"probability": 78, "reason": "Weighed the sighting"}, headers=h)
    led = client.get(base, headers=h).json()
    assert led["prior"] == 40 and led["stated"] == 78 and led["gap_flag"] is False
    led = client.delete(f"{base}/{led['entries'][1]['id']}", headers=h).json()
    assert len(led["entries"]) == 1
    client.post(f"{API}/investigations/{cid}/judgments/{j['id']}/resolve", json={"outcome": True, "note": ""}, headers=h)
    assert client.post(base, json={"label": "late", "p_if_true": 60, "p_if_false": 40}, headers=h).status_code == 409
    assert db.query(AuditRecord).filter(AuditRecord.action == "judgment.bayes_add").count() == 2


def test_reporting_chains_shared_origin_cycle_and_false_confirmation(client, db, org, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    cid = _case(client, h)
    origin = _ev(db, org, "Original tip")              # outside the case
    a = _ev(db, org, "Press report", cred="1")          # graded confirmed
    b = _ev(db, org, "Partner cable", cred="2")
    c = _ev(db, org, "Patrol log", cred="2")            # independent
    x = _ev(db, org, "Forum post A")
    y = _ev(db, org, "Forum post B")
    for e in (a, b, c, x):
        assert client.post(f"{API}/investigations/{cid}/links", json={"record_type": "evidence", "record_id": e.id}, headers=h).status_code == 201
    r = client.get(f"{API}/investigations/{cid}/reporting-chains", headers=h).json()
    assert r["apparent"] == 4 and r["independent"] == 4 and r["shared_clusters"] == 0 and r["false_confirmations"] == []
    link = lambda e, s, rel="repeats": client.post(f"{API}/evidence/{e.id}/reporting-links", json={"source_evidence_id": s.id, "relation": rel}, headers=h)  # noqa: E731
    assert link(a, origin).status_code == 201
    assert link(b, origin, "cites").status_code == 201
    assert link(a, origin).status_code == 409
    assert link(a, a).status_code == 422
    assert link(x, y).status_code == 201 and link(y, x).status_code == 201  # forum posts cite each other
    r = client.get(f"{API}/investigations/{cid}/reporting-chains", headers=h).json()
    assert r["apparent"] == 4 and r["independent"] == 3
    shared = [cl for cl in r["clusters"] if cl["shared"]][0]
    assert shared["origin"][0]["title"] == "Original tip" and shared["origin"][0]["in_case"] is False
    assert {i["title"] for i in shared["items"]} == {"Press report", "Partner cable"}
    assert [[n["title"] for n in cyc] for cyc in r["cycles"]] == [["Forum post A", "Forum post B"]]
    assert r["false_confirmations"] == []  # the patrol log still corroborates from another origin
    lk = client.get(f"{API}/evidence/{a.id}/reporting-links", headers=h).json()
    assert lk["sources"][0]["other"]["title"] == "Original tip"
    assert client.get(f"{API}/evidence/{origin.id}/reporting-links", headers=h).json()["repeated_by"][0]["relation"] in ("repeats", "cites")
    # make the patrol log derive from the same tip, and the forum loop too: nothing independent is left for the press report
    link(c, origin)
    link(x, origin, "same_origin")
    r = client.get(f"{API}/investigations/{cid}/reporting-chains", headers=h).json()
    assert r["independent"] == 1 and [f["title"] for f in r["false_confirmations"]] == ["Press report"]
    hints = client.get(f"{API}/investigations/{cid}/deception-check", headers=h).json()["hints"]
    assert "only 1 independent origin(s) behind 4" in hints["single_source"] and "circular reporting" in hints["unverifiable"]
    lid = client.get(f"{API}/evidence/{c.id}/reporting-links", headers=h).json()["sources"][0]["id"]
    assert client.delete(f"{API}/evidence/{c.id}/reporting-links/{lid}", headers=h).status_code == 200
    assert client.get(f"{API}/investigations/{cid}/reporting-chains", headers=h).json()["false_confirmations"] == []
    assert client.post(f"{API}/evidence/{a.id}/reporting-links", json={"source_evidence_id": c.id}, headers=auth_header(tokens, "viewer")).status_code == 403
    assert db.query(AuditRecord).filter(AuditRecord.action == "evidence.reporting_link").count() >= 6
