from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, get_current_user
from app.db.session import get_db
from app.services import quick_find_service

router = APIRouter(prefix="/search", tags=["search"])


class QuickFindHit(BaseModel):
    type: str
    type_label: str
    id: str
    title: str
    detail: str | None = None
    url: str
    simulated: bool = False


@router.get("/quick", response_model=list[QuickFindHit])
def quick_find(
    q: str = Query(..., min_length=1, max_length=200),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[QuickFindHit]:
    """Records whose title/name contains `q` (or whose id starts with it), for the
    command palette. Each record type is searched only if the caller may open its
    page, and each row passes that page's record-level check; see
    app/services/quick_find_service.py. Not audited per call: it returns titles the
    caller can already list, and it runs on every keystroke."""
    return [QuickFindHit(**hit) for hit in quick_find_service.find(db, current_user, q)]
