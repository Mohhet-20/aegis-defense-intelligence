"""Tamper-evident audit log (app/services/audit_chain.py).

Tampering is simulated the way a database administrator would do it: Core SQL that
bypasses the ORM's append-only guard (the test database has no triggers).
"""
from __future__ import annotations

import threading

from sqlalchemy import create_engine, delete, event, update
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models.audit import AuditChainHead, AuditRecord
from app.models.organization import Organization
from app.services import audit_chain, audit_service

API = "/api/v1"


def _write(db, org_id, n, action="test.action"):
    rows = [audit_service.record(db, action=action, actor_user_id=None, organization_id=org_id,
                                 context_metadata={"i": i, "nested": {"b": [1, 2.5, None], "a": "ü"}}) for i in range(n)]
    db.commit()
    return rows


def test_rows_form_a_contiguous_verified_chain(db, org):
    rows = _write(db, org.id, 5)
    assert [r.chain_seq for r in rows] == [1, 2, 3, 4, 5]
    assert rows[0].prev_hash == audit_chain.GENESIS_HASH
    assert all(rows[i].prev_hash == rows[i - 1].record_hash for i in range(1, 5))
    db.expire_all()  # recompute from what the database returns, not from memory
    report = audit_chain.verify_chain(db, org.id)
    assert report.intact and report.rows_checked == 5 and report.head_seq == 5
    assert report.head_hash == rows[-1].record_hash and report.first_failure is None


def test_each_organization_and_the_system_have_their_own_chain(db, org):
    other = Organization(name="Other org", status="active")
    db.add(other)
    db.commit()
    _write(db, org.id, 2)
    _write(db, other.id, 3)
    _write(db, None, 1)
    assert audit_chain.verify_chain(db, org.id).rows_checked == 2
    assert audit_chain.verify_chain(db, other.id).rows_checked == 3
    assert audit_chain.verify_chain(db, audit_chain.SYSTEM_CHAIN).rows_checked == 1
    assert set(audit_chain.all_chain_keys(db)) >= {org.id, other.id, audit_chain.SYSTEM_CHAIN}


def test_editing_a_row_is_detected(db, org):
    rows = _write(db, org.id, 4)
    db.execute(update(AuditRecord).where(AuditRecord.id == rows[1].id).values(outcome="denied"))
    db.commit()
    db.expire_all()
    report = audit_chain.verify_chain(db, org.id)
    assert not report.intact
    assert report.first_failure == {"seq": 2, "reason": "content_changed", "audit_id": rows[1].id,
                                    "detail": "the row's content no longer matches its hash"}


def test_editing_metadata_or_timestamp_is_detected(db, org):
    rows = _write(db, org.id, 2)
    db.execute(update(AuditRecord).where(AuditRecord.id == rows[0].id).values(context_metadata={"i": 99}))
    db.commit()
    db.expire_all()
    assert audit_chain.verify_chain(db, org.id).first_failure["reason"] == "content_changed"


def test_deleting_a_middle_row_is_detected(db, org):
    rows = _write(db, org.id, 4)
    db.execute(delete(AuditRecord).where(AuditRecord.id == rows[2].id))
    db.commit()
    report = audit_chain.verify_chain(db, org.id)
    assert report.first_failure["reason"] == "missing_row" and report.first_failure["seq"] == 3


def test_deleting_the_newest_rows_is_detected_by_the_head(db, org):
    rows = _write(db, org.id, 4)
    db.execute(delete(AuditRecord).where(AuditRecord.id.in_([rows[2].id, rows[3].id])))
    db.commit()
    report = audit_chain.verify_chain(db, org.id)
    assert report.first_failure["reason"] == "head_mismatch" and report.rows_checked == 2


def test_rehashing_one_row_still_breaks_the_next_link(db, org):
    rows = _write(db, org.id, 3)
    forged = db.get(AuditRecord, rows[1].id)
    db.expunge(forged)
    forged.outcome = "denied"
    new_hash = audit_chain.compute_hash(forged)
    db.execute(update(AuditRecord).where(AuditRecord.id == rows[1].id).values(outcome="denied", record_hash=new_hash))
    db.commit()
    db.expire_all()
    report = audit_chain.verify_chain(db, org.id)
    assert report.first_failure["reason"] == "broken_link" and report.first_failure["seq"] == 3


def test_moving_a_row_to_another_organization_is_detected(db, org):
    other = Organization(name="Elsewhere", status="active")
    db.add(other)
    db.commit()
    rows = _write(db, org.id, 2)
    db.execute(update(AuditRecord).where(AuditRecord.id == rows[0].id).values(organization_id=other.id))
    db.commit()
    db.expire_all()
    assert audit_chain.verify_chain(db, org.id).first_failure["reason"] == "moved_row"


def test_rows_from_before_the_chain_are_counted_as_unchained(db, org):
    db.add(AuditRecord(action="legacy.row", organization_id=org.id, outcome="success", context_metadata={}))
    db.commit()
    _write(db, org.id, 2)
    report = audit_chain.verify_chain(db, org.id)
    assert report.intact and report.rows_checked == 2 and report.unchained_rows == 1


def test_an_empty_chain_is_intact(db, org):
    report = audit_chain.verify_chain(db, org.id)
    assert report.intact and report.rows_checked == 0 and report.head_hash == audit_chain.GENESIS_HASH


def test_rolled_back_writes_leave_no_gap(db, org):
    _write(db, org.id, 1)
    audit_service.record(db, action="will.rollback", actor_user_id=None, organization_id=org.id)
    db.rollback()                         # the head advance rolls back with the row
    _write(db, org.id, 1)
    assert audit_chain.verify_chain(db, org.id).intact


def test_concurrent_writers_never_fork_the_chain(tmp_path, org):
    """Real concurrency: 8 threads, separate connections, one SQLite file."""
    engine = create_engine(f"sqlite:///{tmp_path / 'chain.db'}", connect_args={"timeout": 30, "check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _wal(dbapi_conn, _):  # noqa: ANN001
        dbapi_conn.execute("PRAGMA journal_mode=WAL")

    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    with Session() as s:
        s.add(Organization(id=org.id, name=org.name, status="active"))
        s.commit()
    errors: list[BaseException] = []

    def worker(n: int) -> None:
        try:
            for i in range(10):
                with Session() as s:
                    audit_service.record(s, action="concurrent.write", actor_user_id=None, organization_id=org.id,
                                         context_metadata={"thread": n, "i": i})
                    s.commit()
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors, errors
    with Session() as s:
        report = audit_chain.verify_chain(s, org.id)
        assert report.intact, report.first_failure
        assert report.rows_checked == 80 and s.get(AuditChainHead, org.id).last_seq == 80
    engine.dispose()


def test_integrity_endpoint(client, db, tokens, auth_header, seeded_users):
    admin = auth_header(tokens, "admin")
    r = client.get(f"{API}/audit/integrity", headers=admin)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["intact"] is True and body["rows_checked"] >= 4  # the logins of the `tokens` fixture
    assert len(body["head_hash"]) == 64
    assert client.get(f"{API}/audit/integrity", headers=auth_header(tokens, "analyst")).status_code == 403

    victim = db.query(AuditRecord).filter(AuditRecord.chain_key.is_not(None)).order_by(AuditRecord.chain_seq).first()
    db.execute(update(AuditRecord).where(AuditRecord.id == victim.id).values(action="auth.nothing_to_see"))
    db.commit()
    body = client.get(f"{API}/audit/integrity", headers=admin).json()
    assert body["intact"] is False and body["first_failure"]["reason"] == "content_changed"
    assert body["first_failure"]["audit_id"] == victim.id


def test_audit_records_expose_their_chain_position(client, tokens, auth_header):
    items = client.get(f"{API}/audit", headers=auth_header(tokens, "admin")).json()["items"]
    assert items and all(i["chain_seq"] and len(i["record_hash"]) == 64 for i in items)
