"""Structured analytic techniques on an investigation: ACH matrix scoring, key assumptions check,
devil's-advocate challenges (and the close rule), Admiralty source grading of evidence, and the
estimative-language check."""
from __future__ import annotations

from app.models.audit import AuditRecord
from app.models.evidence import Evidence
from app.models.watchlist import Notification

API = "/api/v1"


def _case(client, h, **body):
    r = client.post(f"{API}/investigations", json={"title": "Case", **body}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def _evidence(db, org, title="Gate camera still"):
    ev = Evidence(organization_id=org.id, evidence_type="note", title=title, content="x")
    db.add(ev)
    db.commit()
    return ev


def _hyp(client, h, cid, title):
    r = client.post(f"{API}/investigations/{cid}/ach/hypotheses", json={"title": title}, headers=h)
    assert r.status_code == 201, r.text
    return next(x for x in r.json()["hypotheses"] if x["title"] == title)["id"]


def _item(client, h, cid, label, **body):
    r = client.post(f"{API}/investigations/{cid}/ach/items", json={"label": label, **body}, headers=h)
    assert r.status_code == 201, r.text
    return next(x for x in r.json()["items"] if x["label"] == label)["id"]


def _rate(client, h, cid, item, hyp, rating):
    r = client.put(f"{API}/investigations/{cid}/ach/ratings", json={"item_id": item, "hypothesis_id": hyp, "rating": rating}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


# ---- ACH ---------------------------------------------------------------------------------------

def test_ach_scores_rank_by_weighted_inconsistency(client, db, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    cid = _case(client, h)["id"]
    empty = client.get(f"{API}/investigations/{cid}/ach", headers=auth_header(tokens, "viewer")).json()
    assert empty["hypotheses"] == [] and empty["summary"]["least_inconsistent"] is None
    insider, outsider, accident = (_hyp(client, h, cid, t) for t in ("Insider", "Outsider", "Accident"))
    badge = _item(client, h, cid, "Badge used at 02:10", weight="high")
    fence = _item(client, h, cid, "Fence intact")
    _rate(client, h, cid, badge, insider, "CC")
    _rate(client, h, cid, badge, outsider, "II")
    _rate(client, h, cid, badge, accident, "I")
    _rate(client, h, cid, fence, insider, "C")
    _rate(client, h, cid, fence, outsider, "I")
    m = _rate(client, h, cid, fence, accident, "C")
    scores = {x["id"]: x["score"] for x in m["hypotheses"]}
    assert scores[insider]["inconsistency"] == 0
    assert scores[outsider]["inconsistency"] == 5.0  # high (2) x II (2) + medium (1) x I (1)
    assert scores[accident]["inconsistency"] == 2.0
    assert m["ranking"] == [insider, accident, outsider]
    assert m["summary"] == {"least_inconsistent": insider, "non_diagnostic_items": 0, "unrated_cells": 0, "cells": 6}
    assert all(i["diagnostic"] for i in m["items"])
    # Rejecting the leader takes it out of the ranking.
    r = client.patch(f"{API}/investigations/{cid}/ach/hypotheses/{insider}", json={"status": "rejected"}, headers=h)
    assert r.json()["ranking"] == [accident, outsider] and r.json()["summary"]["least_inconsistent"] == accident
    # Clearing a cell.
    m = _rate(client, h, cid, fence, accident, None)
    assert m["summary"]["unrated_cells"] == 1
    assert db.query(AuditRecord).filter(AuditRecord.action.like("investigation.ach_%")).count() >= 9


def test_items_rated_the_same_everywhere_are_flagged_non_diagnostic(client, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    cid = _case(client, h)["id"]
    a, b = _hyp(client, h, cid, "A"), _hyp(client, h, cid, "B")
    item = _item(client, h, cid, "Weather was clear")
    _rate(client, h, cid, item, a, "C")
    m = _rate(client, h, cid, item, b, "C")
    assert m["items"][0]["diagnostic"] is False and m["summary"]["non_diagnostic_items"] == 1
    assert m["summary"]["least_inconsistent"] is None  # a tie
    m = _rate(client, h, cid, item, b, "NA")
    assert m["items"][0]["diagnostic"] is None  # only one meaningful rating


def test_ach_validation_and_permissions(client, db, org, tokens, auth_header, b_headers):
    h = auth_header(tokens, "analyst")
    cid = _case(client, h)["id"]
    hyp = _hyp(client, h, cid, "A")
    item = _item(client, h, cid, "X")
    assert client.put(f"{API}/investigations/{cid}/ach/ratings", json={"item_id": item, "hypothesis_id": hyp, "rating": "Z"},
                      headers=h).status_code == 422
    assert client.post(f"{API}/investigations/{cid}/ach/items", json={"label": "Y", "weight": "huge"}, headers=h).status_code == 422
    assert client.patch(f"{API}/investigations/{cid}/ach/hypotheses/{hyp}", json={"status": "maybe"}, headers=h).status_code == 422
    # Evidence must be linked to this case.
    ev = _evidence(db, org)
    assert client.post(f"{API}/investigations/{cid}/ach/items", json={"label": "Y", "evidence_id": ev.id}, headers=h).status_code == 422
    client.post(f"{API}/investigations/{cid}/links", json={"record_type": "evidence", "record_id": ev.id}, headers=h)
    item2 = _item(client, h, cid, "Y", evidence_id=ev.id)
    m = client.get(f"{API}/investigations/{cid}/ach", headers=h).json()
    assert next(i for i in m["items"] if i["id"] == item2)["evidence_title"] == "Gate camera still"
    # Viewers read, cannot write; other organisations cannot see it at all.
    v = auth_header(tokens, "viewer")
    assert client.get(f"{API}/investigations/{cid}/ach", headers=v).status_code == 200
    assert client.post(f"{API}/investigations/{cid}/ach/hypotheses", json={"title": "B"}, headers=v).status_code == 403
    assert client.get(f"{API}/investigations/{cid}/ach", headers=b_headers).status_code == 404
    # Deleting a hypothesis removes its ratings.
    _rate(client, h, cid, item, hyp, "C")
    m = client.delete(f"{API}/investigations/{cid}/ach/hypotheses/{hyp}", headers=h).json()
    assert m["hypotheses"] == [] and all(i["ratings"] == {} for i in m["items"])
    assert client.delete(f"{API}/investigations/{cid}/ach/items/{item}", headers=h).status_code == 200


def test_archived_case_matrix_is_read_only(client, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    cid = _case(client, h)["id"]
    client.post(f"{API}/investigations/{cid}/close", json={"reason": "done"}, headers=h)
    assert client.post(f"{API}/investigations/{cid}/ach/hypotheses", json={"title": "Closed is fine"}, headers=h).status_code == 201
    assert client.post(f"{API}/investigations/{cid}/archive", json={}, headers=h).status_code == 200
    r = client.post(f"{API}/investigations/{cid}/ach/hypotheses", json={"title": "Late"}, headers=h)
    assert r.status_code == 409


# ---- key assumptions ---------------------------------------------------------------------------

def test_assumptions_sort_weakest_first_and_record_review(client, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    cid = _case(client, h)["id"]
    base = f"{API}/investigations/{cid}/assumptions"
    s = client.post(base, json={"statement": "Guards follow the rota", "status": "supported", "basis": "Rota logs"}, headers=h).json()
    u = client.post(base, json={"statement": "Camera clock is right", "wrong_if": "NTP drift"}, headers=h).json()
    assert u["status"] == "untested" and u["reviewed_at"] is None
    assert s["reviewed_by_user_id"] is not None
    r = client.patch(f"{base}/{u['id']}", json={"status": "unsupported"}, headers=h)
    assert r.status_code == 200 and r.json()["reviewed_at"] is not None
    assert [a["statement"] for a in client.get(base, headers=h).json()] == ["Camera clock is right", "Guards follow the rota"]
    assert client.post(base, json={"statement": "x", "status": "sure"}, headers=h).status_code == 422
    assert client.post(base, json={"statement": "x", "hypothesis_id": "nope"}, headers=h).status_code == 404
    assert client.delete(f"{base}/{s['id']}", headers=h).status_code == 204
    assert len(client.get(base, headers=h).json()) == 1


# ---- devil's-advocate challenges ---------------------------------------------------------------

def test_challenge_is_answered_by_the_owner_not_the_raiser(client, db, tokens, auth_header, seeded_users):
    owner, other = auth_header(tokens, "analyst"), auth_header(tokens, "investigator")
    cid = _case(client, owner, assigned_user_id=seeded_users["analyst"].id)["id"]
    base = f"{API}/investigations/{cid}/challenges"
    c = client.post(base, json={"body": "The badge could have been cloned."}, headers=other)
    assert c.status_code == 201, c.text
    c = c.json()
    assert c["status"] == "open" and c["target_type"] == "case"
    note = db.query(Notification).filter_by(user_id=seeded_users["analyst"].id, kind="investigation_challenge").one()
    assert "cloned" not in note.title  # the body is not copied into the notification title
    assert client.post(f"{base}/{c['id']}/respond", json={"response": "No", "outcome": "rebutted"}, headers=other).status_code == 403
    assert client.post(f"{base}/{c['id']}/respond", json={"response": "No", "outcome": "maybe"}, headers=owner).status_code == 422
    r = client.post(f"{base}/{c['id']}/respond", json={"response": "Badge logs show PIN entry.", "outcome": "rebutted"}, headers=owner)
    assert r.status_code == 200 and r.json()["status"] == "answered" and r.json()["outcome"] == "rebutted"
    assert db.query(Notification).filter_by(user_id=seeded_users["investigator"].id, kind="investigation_challenge").count() == 1
    assert client.post(f"{base}/{c['id']}/respond", json={"response": "again", "outcome": "accepted"}, headers=owner).status_code == 409


def test_challenges_can_target_a_hypothesis_and_be_withdrawn(client, tokens, auth_header):
    owner, other = auth_header(tokens, "analyst"), auth_header(tokens, "investigator")
    cid = _case(client, owner)["id"]
    hyp = _hyp(client, owner, cid, "Insider")
    base = f"{API}/investigations/{cid}/challenges"
    assert client.post(base, json={"body": "x", "target_type": "hypothesis", "target_id": "nope"}, headers=other).status_code == 404
    assert client.post(base, json={"body": "x", "target_type": "hypothesis"}, headers=other).status_code == 422
    c = client.post(base, json={"body": "Why not an outsider?", "target_type": "hypothesis", "target_id": hyp}, headers=other).json()
    assert client.post(f"{base}/{c['id']}/withdraw", headers=owner).status_code == 403
    assert client.post(f"{base}/{c['id']}/withdraw", headers=other).json()["status"] == "withdrawn"


def test_open_challenges_block_closing_when_the_policy_says_so(client, tokens, auth_header):
    owner, other, admin = auth_header(tokens, "analyst"), auth_header(tokens, "investigator"), auth_header(tokens, "admin")
    r = client.put(f"{API}/organization/case-policy", json={"due_days": {}, "close_requires_challenges_answered": True}, headers=admin)
    assert r.status_code == 200 and r.json()["close_requires_challenges_answered"] is True
    cid = _case(client, owner)["id"]
    c = client.post(f"{API}/investigations/{cid}/challenges", json={"body": "Check the timeline."}, headers=other).json()
    r = client.post(f"{API}/investigations/{cid}/close", json={"reason": "done"}, headers=owner)
    assert r.status_code == 409 and "challenge" in r.json()["detail"]
    client.post(f"{API}/investigations/{cid}/challenges/{c['id']}/respond", json={"response": "Checked.", "outcome": "accepted"}, headers=owner)
    assert client.post(f"{API}/investigations/{cid}/close", json={"reason": "done"}, headers=owner).status_code == 200


# ---- source grading ----------------------------------------------------------------------------

def test_admiralty_grading_is_validated_audited_and_shown(client, db, org, tokens, auth_header):
    h = auth_header(tokens, "analyst")
    ev = _evidence(db, org)
    r = client.put(f"{API}/evidence/{ev.id}/grade", json={"source_reliability": "B", "info_credibility": "2"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["grade"] == "B2" and r.json()["reliability_label"] == "Usually reliable"
    assert client.get(f"{API}/evidence/{ev.id}", headers=h).json()["source_reliability"] == "B"
    rec = db.query(AuditRecord).filter_by(action="evidence.graded").one()
    assert rec.context_metadata == {"before": None, "after": "B2"}
    assert client.put(f"{API}/evidence/{ev.id}/grade", json={"source_reliability": "G"}, headers=h).status_code == 422
    assert client.put(f"{API}/evidence/{ev.id}/grade", json={"info_credibility": "7"}, headers=h).status_code == 422
    assert client.put(f"{API}/evidence/{ev.id}/grade", json={"source_reliability": "B", "info_credibility": "2"},
                      headers=auth_header(tokens, "viewer")).status_code == 403
    assert client.get(f"{API}/evidence/{ev.id}/grade", headers=auth_header(tokens, "viewer")).json()["grade"] == "B2"
    cleared = client.put(f"{API}/evidence/{ev.id}/grade", json={}, headers=h).json()
    assert cleared["grade"] is None
    assert client.get(f"{API}/evidence/does-not-exist/grade", headers=h).status_code == 404


# ---- estimative language -----------------------------------------------------------------------

def test_wording_check_maps_terms_and_flags_problems(client, tokens, auth_header):
    h = auth_header(tokens, "viewer")
    text = ("The intruder was very likely an insider. It could possibly be a contractor. "
            "We assess with high confidence that the gate is almost certainly compromised and it is unlikely the alarm failed.")
    r = client.post(f"{API}/analysis/estimative-language", json={"text": text, "stated_confidence": "low"}, headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    labels = [t["band"]["label"] for t in body["terms"]]
    assert "very likely" in labels and "almost certain" in [t["band"]["label"] for t in body["terms"]] or "almost certainly" in labels
    kinds = {f["kind"] for f in body["findings"]}
    assert "vague" in kinds  # "could possibly"
    assert "mixed" in kinds  # almost certainly and unlikely in one sentence
    for t in body["terms"]:
        assert text[t["start"]:t["end"]].lower() == t["text"].lower()
    assert body["summary"]["probability_terms"] == len(body["terms"])
    assert client.post(f"{API}/analysis/estimative-language", json={"text": ""}, headers=h).status_code == 422
    assert client.post(f"{API}/analysis/estimative-language", json={"text": "x", "stated_confidence": "total"}, headers=h).status_code == 422
