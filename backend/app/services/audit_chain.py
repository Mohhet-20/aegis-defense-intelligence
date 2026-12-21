"""Tamper-evident audit log: a SHA-256 hash chain per organization.

Every audit row written through audit_service.record() becomes the next link of its
organization's chain (rows without an organization use the `__system__` chain):

    record_hash = SHA-256( canonical JSON of {chain, seq, prev_hash, id, created_at,
                           organization_id, actor_user_id, action, target_type,
                           target_id, outcome, request_id, context_metadata} )

where prev_hash is the previous link's record_hash (64 zeros for the first). Changing,
deleting, inserting or reordering any chained row breaks every later link, and
verify_chain() reports the first break. The chain head (audit_chain_heads) is advanced
with UPDATE ... RETURNING in the writer's own transaction: on PostgreSQL that row lock,
and on SQLite the database write lock, serialise concurrent writers of one chain, so
two transactions can never claim the same position.

What this does NOT stop: someone with write access to the database who rewrites a row
AND recomputes every later hash and the head. Compare the head (GET /audit/integrity,
or scripts/verify_audit_chain.py) with a copy kept outside the database to detect that;
docs/security/AUDIT_GOVERNANCE.md describes the procedure.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.audit import AuditChainHead, AuditRecord

GENESIS_HASH = "0" * 64
SYSTEM_CHAIN = "__system__"
HASH_VERSION = 1


def chain_key_for(organization_id: Optional[str]) -> str:
    return organization_id or SYSTEM_CHAIN


def canonical_metadata(value: Any) -> Any:
    """The form context_metadata is stored and hashed in: plain JSON types only."""
    return json.loads(json.dumps(value or {}, default=str, sort_keys=True))


def _timestamp(value: datetime) -> str:
    value = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    return value.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def compute_hash(row: AuditRecord) -> str:
    payload = {
        "v": HASH_VERSION,
        "chain": row.chain_key,
        "seq": row.chain_seq,
        "prev_hash": row.prev_hash,
        "id": row.id,
        "created_at": _timestamp(row.created_at),
        "organization_id": row.organization_id,
        "actor_user_id": row.actor_user_id,
        "action": row.action,
        "target_type": row.target_type,
        "target_id": row.target_id,
        "outcome": row.outcome,
        "request_id": row.request_id,
        "context_metadata": row.context_metadata,
    }
    data = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def _ensure_head(db: Session, key: str) -> None:
    """Create the chain's head row if it does not exist yet, tolerating a concurrent creator."""
    dialect = db.get_bind().dialect.name
    if dialect in ("sqlite", "postgresql"):
        if dialect == "sqlite":
            from sqlalchemy.dialects.sqlite import insert
        else:
            from sqlalchemy.dialects.postgresql import insert
        db.execute(insert(AuditChainHead).values(chain_key=key, last_seq=0, last_hash=GENESIS_HASH)
                   .on_conflict_do_nothing(index_elements=["chain_key"]))
        return
    if db.get(AuditChainHead, key) is None:  # other engines: best effort (not a supported deployment target)
        with db.begin_nested():
            db.add(AuditChainHead(chain_key=key, last_seq=0, last_hash=GENESIS_HASH))


def link(db: Session, row: AuditRecord) -> None:
    """Make `row` (id, created_at and content already set, not yet flushed) the next link of its chain."""
    key = chain_key_for(row.organization_id)
    _ensure_head(db, key)
    seq, prev = db.execute(
        update(AuditChainHead).where(AuditChainHead.chain_key == key)
        .values(last_seq=AuditChainHead.last_seq + 1)
        .returning(AuditChainHead.last_seq, AuditChainHead.last_hash)
    ).one()
    row.chain_key, row.chain_seq, row.prev_hash = key, int(seq), prev
    row.record_hash = compute_hash(row)
    db.execute(update(AuditChainHead).where(AuditChainHead.chain_key == key).values(last_hash=row.record_hash))


@dataclass
class ChainReport:
    chain_key: str
    intact: bool
    rows_checked: int
    head_seq: int
    head_hash: str
    unchained_rows: int = 0
    first_failure: Optional[dict] = None
    checked_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def as_dict(self) -> dict:
        return asdict(self)


def verify_chain(db: Session, key: str) -> ChainReport:
    """Walk one chain from the first link and recompute every hash. Stops at the first break."""
    head = db.get(AuditChainHead, key)
    head_seq, head_hash = (head.last_seq, head.last_hash) if head else (0, GENESIS_HASH)
    org_filter = AuditRecord.organization_id.is_(None) if key == SYSTEM_CHAIN else AuditRecord.organization_id == key
    unchained = db.scalar(select(func.count()).select_from(AuditRecord).where(org_filter, AuditRecord.chain_key.is_(None))) or 0
    report = ChainReport(chain_key=key, intact=True, rows_checked=0, head_seq=head_seq, head_hash=head_hash,
                         unchained_rows=int(unchained))

    def fail(seq: int, reason: str, detail: str, audit_id: Optional[str] = None) -> ChainReport:
        report.intact = False
        report.first_failure = {"seq": seq, "reason": reason, "detail": detail, "audit_id": audit_id}
        return report

    expected_seq, prev = 1, GENESIS_HASH
    rows = db.execute(select(AuditRecord).where(AuditRecord.chain_key == key).order_by(AuditRecord.chain_seq)
                      .execution_options(yield_per=1000)).scalars()
    for row in rows:
        if row.chain_seq != expected_seq:
            return fail(expected_seq, "missing_row", f"expected link {expected_seq}, found {row.chain_seq}: a row was removed")
        if row.prev_hash != prev:
            return fail(row.chain_seq, "broken_link", "prev_hash does not match the previous link", row.id)
        if (row.organization_id or SYSTEM_CHAIN) != key:
            return fail(row.chain_seq, "moved_row", "the row's organization does not match its chain", row.id)
        if compute_hash(row) != row.record_hash:
            return fail(row.chain_seq, "content_changed", "the row's content no longer matches its hash", row.id)
        prev = row.record_hash
        expected_seq += 1
        report.rows_checked += 1
    if report.rows_checked != head_seq or prev != head_hash:
        return fail(report.rows_checked + 1, "head_mismatch",
                    f"the chain head records {head_seq} links but {report.rows_checked} are present: rows were removed "
                    "from the end, or the head was altered")
    return report


def all_chain_keys(db: Session) -> list[str]:
    keys = {k for (k,) in db.execute(select(AuditChainHead.chain_key))}
    keys |= {k for (k,) in db.execute(select(AuditRecord.chain_key).where(AuditRecord.chain_key.is_not(None)).distinct())}
    return sorted(keys)
