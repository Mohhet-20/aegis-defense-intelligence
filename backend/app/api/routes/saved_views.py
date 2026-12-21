"""Saved views: the caller's own named filter sets for list pages (see app/models/saved_view.py)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, get_current_user
from app.db.session import get_db
from app.schemas.saved_view import SavedViewCreate, SavedViewResponse
from app.services import saved_view_service as svc

router = APIRouter(prefix="/saved-views", tags=["saved views"])


@router.get("", response_model=list[SavedViewResponse])
def list_saved_views(
    page: str = Query(max_length=40),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SavedViewResponse]:
    """Your views for one page, by name. Nobody else's are ever listed."""
    if page not in svc.PAGES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"page must be one of {sorted(svc.PAGES)}")
    return [SavedViewResponse.model_validate(v) for v in svc.list_views(db, current_user.id, page)]


@router.post("", response_model=SavedViewResponse, status_code=status.HTTP_201_CREATED)
def save_view(
    payload: SavedViewCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SavedViewResponse:
    """Saves the page's current filters under a name; the same name again replaces that view."""
    try:
        query = svc.clean_query(payload.page, payload.query)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    view = svc.save_view(db, organization_id=current_user.organization_id, owner_user_id=current_user.id,
                         page=payload.page, name=payload.name, query=query)
    db.commit()
    db.refresh(view)
    return SavedViewResponse.model_validate(view)


@router.delete("/{view_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_view(
    view_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    db.delete(svc.get_own(db, current_user.id, view_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
