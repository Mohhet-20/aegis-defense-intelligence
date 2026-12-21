"""Batch 5: source registry with track record, ICD 203 tradecraft reviews, cross-case actor index."""
from __future__ import annotations

from datetime import datetime, timezone

from app.models.audit import AuditRecord
from app.models.evidence import Evidence
from app.services.source_registry_service import track_record
from app.services.tradecraft_review_service import KEYS, score_of

API = "/api/v1"


def _case(client, h, **body):
    r = client.post(f"{API}/investigations", json={"title": "Case", **body}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _ev(db, org, title, cred=None, rel=None, month=None, **kw):
    e = Evidence(organization_id=org.id, evidence_type="note", title=title, content="x", info_credibility=cred, source_reliability=rel,
                 graded_at=datetime(2026, month, 15, tzinfo=timezone.utc) if month else None, **kw)
    db.add(e)
    db.commit()
    return e


# ---- source registry ---------------------------------------------------------------------------

def test_track_record_rates_and_flags(db, org):
    items = [Evidence(organization_id=org.id, evidence_type="note", title=str(i), content="x", info_credibility=c,
                      graded_at=datetime(2026, m, 1, tzinfo=timezone.utc), created_at=datetime(2026, m, 1, tzinfo=timezone.utc))
             for i, (c, m) in enumerate([("1", 1), ("4", 1), ("5", 2), ("3", 2), ("6", 2), ("4", 3)])]
    r = track_record("B", items)
    assert r["graded"] == 6 and r["judged"] == 5 and r["corroborated"] == 1 and r["refuted"] == 1
    assert r["corroboration_rate"] == 20 and r["flag"] == "below_stated"
    assert [p["month"] for p in r["trend"]] == ["2026-01", "2026-02", "2026-03"] and r["trend"][0]["rate"] == 50
    assert track_record("B", items[:3])["flag"] is None  # too few to judge
    good = [Evidence(organization_id=org.id, evidence_type="note", title=str(i), content="x", info_credibility="2",
                     created_at=datetime(2026, 1, 1, tzinfo=timezone.utc)) for i in range(5)]
    assert track_record("D", good)["flag"] == "above_stated" and track_record(None, good)["flag"] is None


def test_source_registry_attribution_and_track_record(client, db, org, tokens, auth_header, seeded_users):
    h = auth_header(tokens, "analyst")
    r = client.post(f"{API}/intel-sources", json={"codename": "NIGHTJAR", "kind": "human", "stated_reliability": "B",
                                                  "handler_user_id": seeded_users["investigator"].id}, headers=h)
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    assert r.json()["record"]["graded"] == 0 and r.json()["handler_name"]
    assert client.post(f"{API}/intel-sources", json={"codename": "nightjar", "kind": "human"}, headers=h).status_code == 409
    assert client.post(f"{API}/intel-sources", json={"codename": "X", "kind": "psychic"}, headers=h).status_code == 422
    assert client.post(f"{API}/intel-sources", json={"codename": "X", "kind": "human", "handler_user_id": seeded_users["viewer"].id},
                       headers=h).status_code == 422
    items = [_ev(db, org, f"Report {i}", cred=c, rel="B", month=m) for i, (c, m) in enumerate([("1", 1), ("2", 2), ("2", 2), ("4", 3), ("1", 3)])]
    for e in items:
        a = client.put(f"{API}/evidence/{e.id}/intel-source", json={"source_id": sid}, headers=h)
        assert a.status_code == 200 and a.json()["source"]["codename"] == "NIGHTJAR"
    d = client.get(f"{API}/intel-sources/{sid}", headers=auth_header(tokens, "viewer")).json()
    assert d["evidence_count"] == 5 and d["record"]["corroboration_rate"] == 80 and d["record"]["flag"] is None
    assert [p["month"] for p in d["record"]["trend"]] == ["2026-01", "2026-02", "2026-03"]
    assert {e["title"] for e in d["evidence"]} == {f"Report {i}" for i in range(5)} and d["evidence"][0]["grade"]
    # moving an item to another source, then clearing it
    other = client.post(f"{API}/intel-sources", json={"codename": "KESTREL", "kind": "partner"}, headers=h).json()["id"]
    assert client.put(f"{API}/evidence/{items[0].id}/intel-source", json={"source_id": other}, headers=h).json()["source"]["codename"] == "KESTREL"
    assert client.get(f"{API}/intel-sources/{sid}", headers=h).json()["evidence_count"] == 4
    assert client.put(f"{API}/evidence/{items[0].id}/intel-source", json={"source_id": None}, headers=h).json()["source"] is None
    assert client.get(f"{API}/evidence/{items[0].id}/intel-source", headers=h).json() == {"source": None}
    # a source with evidence cannot be deleted, only retired; a retired one takes no new evidence
    assert client.delete(f"{API}/intel-sources/{sid}", headers=h).status_code == 409
    assert client.patch(f"{API}/intel-sources/{sid}", json={"status": "retired"}, headers=h).json()["status"] == "retired"
    assert client.put(f"{API}/evidence/{items[0].id}/intel-source", json={"source_id": sid}, headers=h).status_code == 409
    assert client.delete(f"{API}/intel-sources/{other}", headers=h).status_code == 204
    listing = client.get(f"{API}/intel-sources", headers=h).json()
    assert [s["codename"] for s in listing] == ["NIGHTJAR"]
    assert client.post(f"{API}/intel-sources", json={"codename": "Y", "kind": "human"}, headers=auth_header(tokens, "viewer")).status_code == 403
    actions = {a.action for a in db.query(AuditRecord).filter(AuditRecord.action.like("source.%"))}
    assert {"source.create", "source.attribute", "source.unattribute", "source.update", "source.delete"} <= actions


def test_restricted_evidence_is_counted_not_listed(client, db, org, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    sid = client.post(f"{API}/intel-sources", json={"codename": "OWL", "kind": "technical"}, headers=h).json()["id"]
    open_ev = _ev(db, org, "Open", cred="2")
    secret = _ev(db, org, "Secret", cred="2", access_classification="restricted")
    client.put(f"{API}/evidence/{open_ev.id}/intel-source", json={"source_id": sid}, headers=h)
    admin = auth_header(tokens, "admin")
    assert client.put(f"{API}/evidence/{secret.id}/intel-source", json={"source_id": sid}, headers=admin).status_code == 200
    d = client.get(f"{API}/intel-sources/{sid}", headers=auth_header(tokens, "viewer")).json()
    assert d["evidence_count"] == 2 and d["hidden_evidence"] == 1 and [e["title"] for e in d["evidence"]] == ["Open"]


# ---- tradecraft review -------------------------------------------------------------------------

def _ratings(**over):
    r = {k: {"rating": "meets", "comment": ""} for k in KEYS}
    r.update(over)
    return r


def test_score_of():
    assert score_of({"a": {"rating": "meets"}, "b": {"rating": "partially"}, "c": {"rating": "na"}}) == 75
    assert score_of({"a": {"rating": "na"}}) is None
    assert score_of({"a": {"rating": "not_met"}, "b": {"rating": "meets"}}) == 50


def test_tradecraft_review_signals_and_records(client, db, tokens, auth_header, seeded_users):
    ha = auth_header(tokens, "analyst")
    cid = _case(client, ha, assigned_user_id=seeded_users["analyst"].id)
    base = f"{API}/investigations/{cid}/tradecraft-review"
    o = client.get(base, headers=ha).json()
    assert [s["key"] for s in o["standards"]] == list(KEYS) and o["reviews"] == [] and o["latest_score"] is None
    assert o["signals"]["alternatives"]["ok"] is False and o["signals"]["accuracy"]["ok"] is None
    client.post(f"{API}/investigations/{cid}/judgments", json={"statement": "x", "probability": 70}, headers=ha)
    assert client.get(base, headers=ha).json()["signals"]["uncertainty"]["ok"] is True
    assert client.post(base, json={"ratings": {"sources": {"rating": "meets"}}}, headers=ha).status_code == 422
    assert client.post(base, json={"ratings": _ratings(alternatives={"rating": "not_met", "comment": ""})}, headers=ha).status_code == 422
    hi = auth_header(tokens, "investigator")
    r = client.post(base, json={"ratings": _ratings(alternatives={"rating": "not_met", "comment": "Only one hypothesis"},
                                                    visuals={"rating": "na", "comment": ""},
                                                    change={"rating": "partially", "comment": "No reasons given"}),
                                "summary": "Solid sourcing; consider alternatives."}, headers=hi)
    assert r.status_code == 201, r.text
    rev = r.json()["reviews"][0]
    assert rev["score"] == round(100 * 13 / 16) and not rev["self_review"] and r.json()["latest_score"] == rev["score"]
    assert rev["ratings"]["alternatives"]["comment"] == "Only one hypothesis"
    self_rev = client.post(base, json={"ratings": _ratings()}, headers=ha).json()["reviews"][0]
    assert self_rev["self_review"] and self_rev["score"] == 100
    assert client.post(base, json={"ratings": _ratings()}, headers=auth_header(tokens, "viewer")).status_code == 403
    assert db.query(AuditRecord).filter(AuditRecord.action == "investigation.tradecraft_review").count() == 2


# ---- actor index -------------------------------------------------------------------------------

def test_actor_index_and_cross_case_conflicts(client, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    a, b = _case(client, h, title="Gate"), _case(client, h, title="Depot")
    secret = _case(client, auth_header(tokens, "admin"), title="Secret", is_restricted=True)

    def add(cid, title, when, actors, place, hdr=h, **kw):
        r = client.post(f"{API}/investigations/{cid}/chronology", json={"title": title, "starts_at": when, "actors": actors,
                                                                        "location": place, "certainty": "confirmed", **kw}, headers=hdr)
        assert r.status_code == 201, r.text

    add(a, "Van at gate", "2026-03-01T22:00:00Z", ["Red Van", "K. Mensah"], "North Gate")
    add(b, "Van at depot", "2026-03-01T21:30:00Z", ["red van"], "East Depot", ends_at="2026-03-01T22:30:00Z")
    add(b, "Mensah buys fuel", "2026-03-05T10:00:00Z", ["K. Mensah"], "Fuel stop")
    add(secret, "Van in secret case", "2026-03-02T00:00:00Z", ["Red Van"], "Hidden", hdr=auth_header(tokens, "admin"))
    idx = client.get(f"{API}/actors", headers=h).json()
    names = {x["name"]: x for x in idx["actors"]}
    assert set(names) == {"Red Van", "K. Mensah"} and idx["multi_case"] == 2
    van = names["Red Van"]
    assert van["entries"] == 2 and {c["title"] for c in van["cases"]} == {"Gate", "Depot"} and van["with"] == ["K. Mensah"]
    assert van["first_seen"].startswith("2026-03-01T21:30")
    assert [x["name"] for x in client.get(f"{API}/actors?q=mens", headers=h).json()["actors"]] == ["K. Mensah"]
    t = client.get(f"{API}/actors/timeline", params={"name": "RED VAN"}, headers=h).json()
    assert t["name"] == "Red Van" and [e["title"] for e in t["entries"]] == ["Van at depot", "Van at gate"]
    assert len(t["conflicts"]) == 1 and t["conflicts"][0]["cross_case"] and t["conflicts"][0]["kind"] == "contradiction"
    admin_idx = client.get(f"{API}/actors", headers=auth_header(tokens, "admin")).json()
    assert next(x for x in admin_idx["actors"] if x["name"] == "Red Van")["entries"] == 3
    assert client.get(f"{API}/actors/timeline", params={"name": " "}, headers=h).status_code == 422
