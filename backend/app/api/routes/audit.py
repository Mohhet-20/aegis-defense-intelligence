from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.pagination import paginate
from app.core.security import AuthenticatedUser, Permission, require_permission
from app.db.session import get_db
from app.models.audit import AuditRecord
from app.schemas.audit import AuditChainReport, AuditCheckpoint, AuditCheckpointVerdict, AuditPublicKey, AuditRecordResponse
from app.schemas.common import Page, PageParams
from app.services import audit_chain, audit_checkpoint, audit_service

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("", response_model=Page[AuditRecordResponse])
def list_audit_records(
    actor_user_id: Optional[str] = Query(default=None, max_length=36),
    action: Optional[str] = Query(default=None, max_length=100),
    action_prefix: Optional[str] = Query(default=None, max_length=100),
    target_type: Optional[str] = Query(default=None, max_length=50),
    target_id: Optional[str] = Query(default=None, max_length=36),
    outcome: Optional[str] = Query(default=None, pattern="^(success|failure|denied)$"),
    request_id: Optional[str] = Query(default=None, max_length=64),
    created_from: Optional[datetime] = None,
    created_to: Optional[datetime] = None,
    page_params: PageParams = Depends(),
    current_user: AuthenticatedUser = Depends(require_permission(Permission.AUDIT_READ)),
    db: Session = Depends(get_db),
) -> Page:
    """Restricted to AUDIT_READ (administrator by default). Strictly scoped
    to THIS organization: system-level rows (organization_id NULL) and other
    organizations' rows are never returned (fixed a defect where
    NULL-org rows were visible to every organization's administrator). The
    API is read-only -- there is no update or delete route for audit rows."""
    stmt = audit_service.build_query(
        current_user.organization_id, actor_user_id=actor_user_id, action=action, action_prefix=action_prefix,
        target_type=target_type, target_id=target_id, outcome=outcome, request_id=request_id,
        created_from=created_from, created_to=created_to,
    )
    return paginate(db, stmt, page_params.page, page_params.page_size, AuditRecordResponse)


@router.get("/actions", response_model=list[str])
def list_audit_actions(
    current_user: AuthenticatedUser = Depends(require_permission(Permission.AUDIT_READ)),
    db: Session = Depends(get_db),
) -> list[str]:
    return audit_service.distinct_actions(db, current_user.organization_id)


@router.get("/integrity", response_model=AuditChainReport)
def verify_audit_integrity(
    current_user: AuthenticatedUser = Depends(require_permission(Permission.AUDIT_READ)),
    db: Session = Depends(get_db),
) -> AuditChainReport:
    """Recomputes this organization's audit hash chain and reports the first break (a row
    changed, removed, inserted or moved) or `intact: true`. `head_seq`/`head_hash` identify
    the latest link: keep a copy outside the database and compare it later to detect a
    wholesale rewrite (docs/security/AUDIT_GOVERNANCE.md). Read-only; the run is not audited."""
    return AuditChainReport(**audit_chain.verify_chain(db, current_user.organization_id).as_dict())


@router.get("/checkpoint/public-key", response_model=AuditPublicKey)
def audit_checkpoint_public_key(
    current_user: AuthenticatedUser = Depends(require_permission(Permission.AUDIT_READ)),
) -> AuditPublicKey:
    """The Ed25519 public key that checkpoint signatures verify against (safe to share)."""
    return AuditPublicKey(**audit_checkpoint.public_key_info())


@router.post("/checkpoint", response_model=AuditCheckpoint, status_code=status.HTTP_201_CREATED)
def issue_audit_checkpoint(
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission(Permission.AUDIT_READ)),
    db: Session = Depends(get_db),
) -> AuditCheckpoint:
    """Signs the current head of this organization's audit chain. Keep the result outside the
    database; POST it to /audit/checkpoint/verify later (or check it offline with
    scripts/verify_audit_checkpoint.py). 409 while the chain is broken or empty."""
    try:
        checkpoint = audit_checkpoint.issue(db, current_user.organization_id)
    except audit_checkpoint.CheckpointRefused as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    audit_service.record(
        db, action="audit.checkpoint_issued", actor_user_id=current_user.id, organization_id=current_user.organization_id,
        target_type="audit_chain", target_id=current_user.organization_id,
        request_id=getattr(request.state, "request_id", None),
        context_metadata={"head_seq": checkpoint["head_seq"], "head_hash": checkpoint["head_hash"], "key_id": checkpoint["key_id"]},
    )
    db.commit()
    return AuditCheckpoint(**checkpoint)


@router.post("/checkpoint/verify", response_model=AuditCheckpointVerdict)
def verify_audit_checkpoint(
    checkpoint: dict[str, Any] = Body(..., max_length=20),
    current_user: AuthenticatedUser = Depends(require_permission(Permission.AUDIT_READ)),
    db: Session = Depends(get_db),
) -> AuditCheckpointVerdict:
    """Checks a saved checkpoint: signed by this server, and history up to its link unchanged.
    Read-only; the check is not audited."""
    return AuditCheckpointVerdict(**audit_checkpoint.verify(db, current_user.organization_id, checkpoint).as_dict())


@router.get("/{audit_id}", response_model=AuditRecordResponse)
def get_audit_record(
    audit_id: str,
    current_user: AuthenticatedUser = Depends(require_permission(Permission.AUDIT_READ)),
    db: Session = Depends(get_db),
) -> AuditRecordResponse:
    row = db.execute(
        select(AuditRecord).where(AuditRecord.id == audit_id, AuditRecord.organization_id == current_user.organization_id)
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audit record not found")
    return AuditRecordResponse.model_validate(row)
