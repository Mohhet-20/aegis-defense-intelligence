"""Signed audit checkpoints (app/services/audit_checkpoint.py): genuine checkpoints verify,
and a wholesale rewrite of history, which the hash chain alone cannot see, is detected."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from sqlalchemy import delete, update

from app.core.config import get_settings
from app.models.audit import AuditChainHead, AuditRecord
from app.models.organization import Organization
from app.services import audit_chain, audit_checkpoint, audit_service

API = "/api/v1"
SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "verify_audit_checkpoint.py"


def _write(db, org_id, n):
    rows = [audit_service.record(db, action="test.action", actor_user_id=None, organization_id=org_id,
                                 context_metadata={"i": i}) for i in range(n)]
    db.commit()
    return rows


def _rewrite_everything_from(db, org_id, seq):
    """The attack the chain alone cannot catch: change one old row, then recompute every
    later hash and the head so the chain verifies as intact again."""
    rows = db.query(AuditRecord).filter(AuditRecord.chain_key == org_id).order_by(AuditRecord.chain_seq).all()
    prev = audit_chain.GENESIS_HASH
    for row in rows:
        db.expunge(row)
        if row.chain_seq == seq:
            row.outcome = "denied"
        row.prev_hash = prev
        new_hash = audit_chain.compute_hash(row)
        db.execute(update(AuditRecord).where(AuditRecord.id == row.id)
                   .values(outcome=row.outcome, prev_hash=prev, record_hash=new_hash))
        prev = new_hash
    db.execute(update(AuditChainHead).where(AuditChainHead.chain_key == org_id).values(last_hash=prev))
    db.commit()
    db.expire_all()


def test_a_fresh_checkpoint_verifies(db, org):
    _write(db, org.id, 3)
    cp = audit_checkpoint.issue(db, org.id)
    assert cp["head_seq"] == 3 and cp["algorithm"] == "Ed25519"
    _write(db, org.id, 2)  # history keeps growing after the checkpoint
    v = audit_checkpoint.verify(db, org.id, cp)
    assert v.valid and v.history_matches and v.current_head_seq == 5
    assert "2 links added since" in v.detail
    _write(db, org.id, 1)
    one = audit_checkpoint.issue(db, org.id)
    assert "(nothing added since)" in audit_checkpoint.verify(db, org.id, one).detail
    _write(db, org.id, 1)
    assert "(1 link added since)" in audit_checkpoint.verify(db, org.id, one).detail


def test_a_full_rewrite_passes_the_chain_check_but_not_the_checkpoint(db, org):
    _write(db, org.id, 4)
    cp = audit_checkpoint.issue(db, org.id)
    _rewrite_everything_from(db, org.id, 2)
    assert audit_chain.verify_chain(db, org.id).intact  # the chain alone is fooled
    v = audit_checkpoint.verify(db, org.id, cp)
    assert not v.valid and v.signature_valid and not v.history_matches
    assert "rewritten" in v.detail


def test_deleting_rows_after_the_checkpoint_link_is_detected(db, org):
    _write(db, org.id, 3)
    cp = audit_checkpoint.issue(db, org.id)
    db.execute(delete(AuditRecord).where(AuditRecord.chain_key == org.id))
    db.execute(update(AuditChainHead).where(AuditChainHead.chain_key == org.id).values(last_seq=0, last_hash=audit_chain.GENESIS_HASH))
    db.commit()
    v = audit_checkpoint.verify(db, org.id, cp)
    assert not v.valid and "no longer exists" in v.detail


def test_an_edited_checkpoint_is_rejected(db, org):
    _write(db, org.id, 3)
    cp = audit_checkpoint.issue(db, org.id)
    forged = {**cp, "head_seq": 2}
    v = audit_checkpoint.verify(db, org.id, forged)
    assert not v.valid and not v.signature_valid and "altered" in v.detail


def test_a_checkpoint_from_another_key_is_not_accepted(db, org, monkeypatch):
    _write(db, org.id, 2)
    cp = audit_checkpoint.issue(db, org.id)
    monkeypatch.setattr(get_settings(), "AUDIT_SIGNING_KEY", "a-completely-different-signing-seed")
    v = audit_checkpoint.verify(db, org.id, cp)
    assert not v.valid and not v.issued_by_this_server and "different key" in v.detail


def test_another_organizations_checkpoint_does_not_verify_here(db, org):
    other = Organization(name="Elsewhere")
    db.add(other)
    db.commit()
    _write(db, other.id, 2)
    _write(db, org.id, 2)
    cp = audit_checkpoint.issue(db, other.id)
    v = audit_checkpoint.verify(db, org.id, cp)
    assert not v.valid and "another organization" in v.detail


def test_a_broken_or_empty_chain_is_never_checkpointed(db, org):
    import pytest

    with pytest.raises(audit_checkpoint.CheckpointRefused, match="empty"):
        audit_checkpoint.issue(db, org.id)
    rows = _write(db, org.id, 3)
    db.execute(update(AuditRecord).where(AuditRecord.id == rows[0].id).values(outcome="denied"))
    db.commit()
    db.expire_all()
    with pytest.raises(audit_checkpoint.CheckpointRefused, match="broken at link 1"):
        audit_checkpoint.issue(db, org.id)


def test_malformed_input_is_answered_not_crashed(db, org):
    _write(db, org.id, 1)
    assert "missing" in audit_checkpoint.verify(db, org.id, {"hello": "world"}).detail
    cp = audit_checkpoint.issue(db, org.id)
    assert not audit_checkpoint.verify(db, org.id, {**cp, "signature": "!!not-base64!!"}).valid


def test_api_issue_verify_and_public_key(client, db, tokens, auth_header, seeded_users):
    admin = auth_header(tokens, "admin")
    issued = client.post(f"{API}/audit/checkpoint", headers=admin)
    assert issued.status_code == 201, issued.text
    cp = issued.json()
    key = client.get(f"{API}/audit/checkpoint/public-key", headers=admin).json()
    assert key["key_id"] == cp["key_id"] and key["public_key"] == cp["public_key"]
    assert key["public_key_pem"].startswith("-----BEGIN PUBLIC KEY-----")
    verdict = client.post(f"{API}/audit/checkpoint/verify", json=cp, headers=admin).json()
    assert verdict["valid"] is True
    # Issuing is itself audited, and lands after the certified head.
    row = db.query(AuditRecord).filter_by(action="audit.checkpoint_issued").one()
    assert row.chain_seq == cp["head_seq"] + 1 and row.context_metadata["head_hash"] == cp["head_hash"]
    for role in ("analyst", "investigator", "viewer"):
        assert client.post(f"{API}/audit/checkpoint", headers=auth_header(tokens, role)).status_code == 403


def test_offline_script_checks_the_signature_against_a_pinned_key(db, org, tmp_path):
    _write(db, org.id, 2)
    cp = audit_checkpoint.issue(db, org.id)
    good = tmp_path / "cp.json"
    good.write_text(json.dumps(cp), encoding="utf-8")
    pinned = audit_checkpoint.public_key_info()["public_key"]
    run = lambda path, *extra: subprocess.run([sys.executable, str(SCRIPT), str(path), *extra],  # noqa: E731
                                              capture_output=True, text=True)
    ok = run(good, "--public-key", pinned)
    assert ok.returncode == 0 and "valid signature" in ok.stdout
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({**cp, "head_hash": "0" * 64}), encoding="utf-8")
    assert run(bad, "--public-key", pinned).returncode == 1
    # A forger who swaps in their own key can fool the embedded-key check, never the pinned one.
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    mallory = Ed25519PrivateKey.generate()
    forged = {**cp, "head_hash": "f" * 64}
    forged["signature"] = audit_checkpoint._b64(mallory.sign(audit_checkpoint.signing_bytes(forged)))
    forged["public_key"] = audit_checkpoint._b64(mallory.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))
    forged_file = tmp_path / "forged.json"
    forged_file.write_text(json.dumps(forged), encoding="utf-8")
    assert run(forged_file).returncode == 0  # integrity only: documented limitation
    assert run(forged_file, "--public-key", pinned).returncode == 1
