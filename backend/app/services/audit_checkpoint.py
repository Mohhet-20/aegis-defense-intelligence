"""Signed audit checkpoints: an Ed25519 signature over an organization's chain head.

The hash chain (app/services/audit_chain.py) detects any edit, insertion or deletion
of audit rows, except a wholesale rewrite in which every later hash and the head are
recomputed. A checkpoint closes that gap. It is a small signed statement, "link
`head_seq` of this organization's chain had hash `head_hash` at `issued_at`", that the
operator keeps outside the database (a ticket, a WORM bucket, a printed report).
Verifying it later proves that the server issued it and that history up to that link
is unchanged. Anyone with the public key can check the signature offline:
scripts/verify_audit_checkpoint.py.

The signing key is derived (HKDF-SHA256) from AUDIT_SIGNING_KEY, or from SECRET_KEY
when that is empty. It never leaves the process; only the public key is published.
A checkpoint is refused while the chain is broken, so a tampered state can't be signed.
"""
from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.audit import AuditRecord
from app.services import audit_chain

CHECKPOINT_VERSION = 1
ALGORITHM = "Ed25519"
SIGNED_FIELDS = ("version", "algorithm", "chain_key", "head_seq", "head_hash", "issued_at", "key_id")


class CheckpointRefused(Exception):
    pass


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _private_key() -> Ed25519PrivateKey:
    s = get_settings()
    seed = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"aegis/audit-checkpoint/ed25519/v1").derive(
        (s.AUDIT_SIGNING_KEY or s.SECRET_KEY).encode())
    return Ed25519PrivateKey.from_private_bytes(seed)


def public_key_raw() -> bytes:
    return _private_key().public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def key_id(public_raw: Optional[bytes] = None) -> str:
    return hashlib.sha256(public_raw or public_key_raw()).hexdigest()[:16]


def public_key_info() -> dict[str, str]:
    raw = public_key_raw()
    pem = _private_key().public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    return {"algorithm": ALGORITHM, "key_id": key_id(raw), "public_key": _b64(raw), "public_key_pem": pem.decode()}


def signing_bytes(checkpoint: dict[str, Any]) -> bytes:
    """The exact bytes that are signed: the signed fields as compact, key-sorted JSON."""
    return json.dumps({k: checkpoint[k] for k in SIGNED_FIELDS}, sort_keys=True, separators=(",", ":")).encode()


def issue(db: Session, organization_id: str, now: Optional[datetime] = None) -> dict[str, Any]:
    report = audit_chain.verify_chain(db, organization_id)
    if not report.intact:
        failure = report.first_failure or {}
        raise CheckpointRefused(f"The audit chain is broken at link {failure.get('seq')} ({failure.get('reason')}); "
                                "a checkpoint would certify a tampered state.")
    if report.head_seq == 0:
        raise CheckpointRefused("The audit chain is empty: there is nothing to checkpoint yet.")
    raw = public_key_raw()
    body: dict[str, Any] = {
        "version": CHECKPOINT_VERSION, "algorithm": ALGORITHM, "chain_key": organization_id,
        "head_seq": report.head_seq, "head_hash": report.head_hash,
        "issued_at": (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ"), "key_id": key_id(raw),
    }
    body["signature"] = _b64(_private_key().sign(signing_bytes(body)))
    body["public_key"] = _b64(raw)
    return body


def signature_valid(checkpoint: dict[str, Any], public_raw: bytes) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(public_raw).verify(_unb64(str(checkpoint["signature"])), signing_bytes(checkpoint))
        return True
    except (InvalidSignature, KeyError, ValueError, TypeError):
        return False


@dataclass
class CheckpointVerdict:
    valid: bool
    signature_valid: bool
    issued_by_this_server: bool
    history_matches: bool
    chain_intact: bool
    current_head_seq: int
    detail: str

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def verify(db: Session, organization_id: str, checkpoint: dict[str, Any]) -> CheckpointVerdict:
    """Is this checkpoint genuine, and is history up to it unchanged?"""
    report = audit_chain.verify_chain(db, organization_id)

    def verdict(detail: str, *, sig: bool = False, ours: bool = False, history: bool = False) -> CheckpointVerdict:
        return CheckpointVerdict(valid=sig and ours and history and report.intact, signature_valid=sig,
                                 issued_by_this_server=ours, history_matches=history, chain_intact=report.intact,
                                 current_head_seq=report.head_seq, detail=detail)

    missing = [k for k in (*SIGNED_FIELDS, "signature") if k not in checkpoint]
    if missing:
        return verdict(f"Not a checkpoint: missing {', '.join(missing)}.")
    ours = checkpoint.get("key_id") == key_id()
    if not signature_valid(checkpoint, public_key_raw()):
        if ours:
            return verdict("The signature does not match: the checkpoint was altered after it was issued.")
        return verdict("Signed with a different key than this server's current one (AUDIT_SIGNING_KEY or "
                       "SECRET_KEY changed, or it comes from another installation). Verify it offline "
                       "with the public key it was issued with.")
    if checkpoint["chain_key"] != organization_id:
        return verdict("This checkpoint belongs to another organization's audit chain.", sig=True, ours=True)
    try:
        seq = int(checkpoint["head_seq"])
    except (TypeError, ValueError):
        return verdict("head_seq is not a number.", sig=True, ours=True)
    row_hash = db.scalar(select(AuditRecord.record_hash).where(AuditRecord.chain_key == organization_id,
                                                               AuditRecord.chain_seq == seq))
    if row_hash is None:
        return verdict(f"Link {seq} no longer exists: audit rows were removed after the checkpoint.", sig=True, ours=True)
    if row_hash != checkpoint["head_hash"]:
        return verdict(f"Link {seq} has a different hash than when the checkpoint was issued: history before the "
                       "checkpoint was rewritten.", sig=True, ours=True)
    if not report.intact:
        failure = report.first_failure or {}
        return verdict(f"Link {seq} still matches, but the chain is broken at link {failure.get('seq')} "
                       f"({failure.get('reason')}).", sig=True, ours=True, history=True)
    added = report.head_seq - seq
    since = "nothing added since" if added == 0 else f"{added} link{'s' if added != 1 else ''} added since"
    return verdict(f"Genuine, and history up to link {seq} is unchanged ({since}).", sig=True, ours=True, history=True)
