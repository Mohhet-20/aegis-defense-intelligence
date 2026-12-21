from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class AuditRecordResponse(BaseModel):
    id: str
    organization_id: Optional[str]
    actor_user_id: Optional[str]
    action: str
    target_type: Optional[str]
    target_id: Optional[str]
    outcome: str
    request_id: Optional[str]
    context_metadata: dict
    created_at: datetime
    chain_seq: Optional[int] = None
    record_hash: Optional[str] = None

    model_config = {"from_attributes": True}


class AuditChainFailure(BaseModel):
    seq: int
    reason: str  # missing_row | broken_link | moved_row | content_changed | head_mismatch
    detail: str
    audit_id: Optional[str] = None


class AuditChainReport(BaseModel):
    """Result of recomputing one organization's audit hash chain (app/services/audit_chain.py)."""
    chain_key: str
    intact: bool
    rows_checked: int
    head_seq: int
    head_hash: str
    unchained_rows: int  # written before the chain existed; not covered
    first_failure: Optional[AuditChainFailure] = None
    checked_at: str


class AuditPublicKey(BaseModel):
    algorithm: str
    key_id: str
    public_key: str  # raw 32-byte Ed25519 key, base64url without padding
    public_key_pem: str


class AuditCheckpoint(BaseModel):
    version: int
    algorithm: str
    chain_key: str
    head_seq: int
    head_hash: str
    issued_at: str
    key_id: str
    signature: str
    public_key: str


class AuditCheckpointVerdict(BaseModel):
    valid: bool
    signature_valid: bool
    issued_by_this_server: bool
    history_matches: bool
    chain_intact: bool
    current_head_seq: int
    detail: str
