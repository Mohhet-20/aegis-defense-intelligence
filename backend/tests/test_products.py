"""Batch 6: deception checks (MOM / POP / MOSES / EVE) and intelligence products with coordination and dissent."""
from __future__ import annotations

from app.models.audit import AuditRecord
from app.models.evidence import Evidence
from app.models.watchlist import Notification
from app.services.deception_service import KEYS, score

API = "/api/v1"


def _case(client, h, **body):
    r = client.post(f"{API}/investigations", json={"title": "Case", **body}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _answers(value="no", **over):
    return {k: {"answer": over.get(k, value), "note": ""} for k in KEYS}


def test_deception_scoring():
    assert score({k: {"answer": "no"} for k in KEYS}) == {"risk": 0, "level": "low", "groups": {"mom": 0, "pop": 0, "moses": 0, "eve": 0}}
    s = score({k: {"answer": "yes" if k in ("motive", "opportunity", "means") else "no"} for k in KEYS})
    assert s["groups"]["mom"] == 100 and s["risk"] == 25 and s["level"] == "moderate"
    assert score({k: {"answer": "unknown"} for k in KEYS})["risk"] == 50  # not knowing is not reassurance
    assert score({k: {"answer": "yes"} for k in KEYS})["level"] == "high"


def test_deception_check_records_and_hints(client, db, org, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    cid = _case(client, h)
    ov = client.get(f"{API}/investigations/{cid}/deception-check", headers=h).json()
    assert [g["key"] for g in ov["groups"]] == ["mom", "pop", "moses", "eve"] and ov["checks"] == [] and ov["hints"] == {}
    e = Evidence(organization_id=org.id, evidence_type="note", title="Tip", content="x", info_credibility="5", source_reliability="E")
    db.add(e)
    db.commit()
    assert client.post(f"{API}/investigations/{cid}/links", json={"record_type": "evidence", "record_id": e.id}, headers=h).status_code == 201
    hints = client.get(f"{API}/investigations/{cid}/deception-check", headers=h).json()["hints"]
    assert "single_source" in hints and "inconsistent" in hints
    partial = {k: v for k, v in _answers().items() if k != "missing"}
    assert client.post(f"{API}/investigations/{cid}/deception-check", json={"answers": partial}, headers=h).status_code == 422
    bad = _answers()
    bad["motive"] = {"answer": "maybe"}
    assert client.post(f"{API}/investigations/{cid}/deception-check", json={"answers": bad}, headers=h).status_code == 422
    r = client.post(f"{API}/investigations/{cid}/deception-check",
                    json={"answers": _answers(motive="yes", means="partly", too_good="yes"), "summary": "Watch the tip."}, headers=h)
    assert r.status_code == 201, r.text
    c = r.json()["checks"][0]
    assert c["risk"] == round(100 * 5 / 24) and c["level"] == "low" and c["groups"]["mom"] == 50 and c["summary"] == "Watch the tip."
    assert client.post(f"{API}/investigations/{cid}/deception-check", json={"answers": _answers()},
                       headers=auth_header(tokens, "viewer")).status_code == 403
    assert db.query(AuditRecord).filter(AuditRecord.action == "investigation.deception_check").count() == 1


def test_product_coordination_dissent_and_publish(client, db, tokens, auth_header, seeded_users):
    h = auth_header(tokens, "analyst")
    hi = auth_header(tokens, "investigator")
    cid = _case(client, h)
    j = client.post(f"{API}/investigations/{cid}/judgments", json={"statement": "They will probe again", "probability": 70}, headers=h).json()
    r = client.post(f"{API}/products", json={"investigation_id": cid, "title": "Perimeter assessment", "bluf": "More probing is likely.",
                                              "body": "Details.", "marking": "restricted", "judgment_ids": [j["id"]]}, headers=h)
    assert r.status_code == 201, r.text
    p = r.json()
    pid = p["id"]
    assert p["status"] == "draft" and p["version"] == 1 and p["judgments"][0]["term"] and p["author_name"]
    assert client.post(f"{API}/products", json={"investigation_id": cid, "title": "X", "judgment_ids": ["nope"]}, headers=h).status_code == 422
    assert client.post(f"{API}/products/{pid}/publish", headers=h).json()["detail"] == "Send the product for coordination first."
    inv_id, viewer_id, me = seeded_users["investigator"].id, seeded_users["viewer"].id, seeded_users["analyst"].id
    assert client.post(f"{API}/products/{pid}/coordination", json={"user_ids": [viewer_id]}, headers=h).status_code == 422
    assert client.post(f"{API}/products/{pid}/coordination", json={"user_ids": [me]}, headers=h).status_code == 422
    r = client.post(f"{API}/products/{pid}/coordination", json={"user_ids": [inv_id]}, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "coordination" and r.json()["coordination"][0]["position"] is None
    assert db.query(Notification).filter(Notification.user_id == inv_id, Notification.kind == "investigation_product").count() == 1
    mine = client.get(f"{API}/products", headers=hi).json()
    assert mine[0]["id"] == pid and mine[0]["awaiting_me"] is True
    assert client.post(f"{API}/products/{pid}/publish", headers=h).status_code == 409  # not everyone answered
    assert client.post(f"{API}/products/{pid}/respond", json={"position": "concur"}, headers=h).status_code == 403
    assert client.post(f"{API}/products/{pid}/respond", json={"position": "non_concur"}, headers=hi).status_code == 422
    r = client.post(f"{API}/products/{pid}/respond", json={"position": "non_concur", "comment": "The pattern fits drills too."}, headers=hi)
    assert r.status_code == 200 and r.json()["ready_to_publish"] is True and r.json()["alternative_views"][0]["comment"].startswith("The pattern")
    # an edit in coordination starts version 2 and asks again
    r = client.patch(f"{API}/products/{pid}", json={"bluf": "More probing is likely; drills cannot be ruled out."}, headers=h)
    assert r.json()["version"] == 2 and r.json()["ready_to_publish"] is False and r.json()["earlier_answers"] == 1
    assert client.post(f"{API}/products/{pid}/respond", json={"position": "concur_with_comment", "comment": "Better."}, headers=hi).status_code == 200
    r = client.post(f"{API}/products/{pid}/publish", headers=h)
    assert r.status_code == 200 and r.json()["status"] == "published" and r.json()["published_by_name"]
    assert client.patch(f"{API}/products/{pid}", json={"title": "Y"}, headers=h).status_code == 409
    assert client.delete(f"{API}/products/{pid}", headers=h).status_code == 409
    md = client.get(f"{API}/products/{pid}/export", headers=auth_header(tokens, "viewer"))
    assert md.status_code == 200 and md.text.startswith("RESTRICTED") and md.text.rstrip().endswith("RESTRICTED")
    assert "that they will probe again." in md.text and "Better." in md.text and "attachment" in md.headers["content-disposition"]
    assert client.post(f"{API}/products/{pid}/withdraw", json={"reason": ""}, headers=h).status_code == 422
    assert client.post(f"{API}/products/{pid}/withdraw", json={"reason": "Superseded"}, headers=h).json()["status"] == "withdrawn"
    actions = {a.action for a in db.query(AuditRecord).filter(AuditRecord.action.like("product.%"))}
    assert {"product.create", "product.coordinate", "product.respond", "product.publish", "product.export", "product.withdraw"} <= actions


def test_products_hidden_with_case_and_draft_delete(client, db, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    cid = _case(client, h)
    pid = client.post(f"{API}/products", json={"investigation_id": cid, "title": "Draft"}, headers=h).json()["id"]
    assert client.get(f"{API}/products/missing", headers=h).status_code == 404
    assert client.get(f"{API}/products", params={"status": "bogus"}, headers=h).status_code == 422
    assert [p["id"] for p in client.get(f"{API}/products", params={"investigation_id": cid}, headers=h).json()] == [pid]
    assert client.post(f"{API}/products", json={"investigation_id": cid, "title": "X"}, headers=auth_header(tokens, "viewer")).status_code == 403
    assert client.delete(f"{API}/products/{pid}", headers=h).status_code == 204
    assert client.get(f"{API}/products/{pid}", headers=h).status_code == 404
