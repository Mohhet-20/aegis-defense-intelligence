"""Watchlists (personal saved event filters) and the caller's in-app notifications."""
from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, Permission, get_current_user, require_permission
from app.db.session import get_db
from app.models.user import User
from app.models.watchlist import Watchlist
from app.schemas.watchlist import (
    NotificationOption,
    NotificationPreferences,
    NotificationPreferencesUpdate,
    NotificationResponse,
    UnreadCount,
    WatchlistMatch,
    WatchlistPreview,
    WatchlistRequest,
    WatchlistResponse,
)
from app.services import audit_service, notification_preferences as prefs, watchlist_service as svc

router = APIRouter(prefix="/watchlists", tags=["watchlists"])
notifications_router = APIRouter(prefix="/notifications", tags=["notifications"])

_READ = require_permission(Permission.EVENT_READ)


def _out(wl: Watchlist) -> WatchlistResponse:
    return WatchlistResponse(
        id=wl.id, name=wl.name, keywords=wl.keywords, priorities=svc._split(wl.priorities),
        event_types=svc._split(wl.event_types), source_id=wl.source_id, is_active=wl.is_active,
        match_count=wl.match_count or 0, last_matched_at=wl.last_matched_at, created_at=wl.created_at,
        updated_at=wl.updated_at,
    )


def _input(p: WatchlistRequest) -> svc.WatchlistInput:
    return svc.WatchlistInput(name=p.name, keywords=p.keywords, priorities=tuple(p.priorities),
                              event_types=tuple(p.event_types), source_id=p.source_id, is_active=p.is_active)


def _mine(db: Session, current_user: AuthenticatedUser, watchlist_id: str) -> Watchlist:
    wl = svc.owned(db, current_user.id, watchlist_id)
    if wl is None:  # someone else's watchlist looks exactly like a missing one
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watchlist not found")
    return wl


def _audit(db: Session, request: Request, user: AuthenticatedUser, action: str, wl: Watchlist) -> None:
    audit_service.record(
        db, action=action, actor_user_id=user.id, organization_id=user.organization_id, target_type="watchlist",
        target_id=wl.id, request_id=getattr(request.state, "request_id", None), context_metadata={"name": wl.name},
    )


@router.get("", response_model=list[WatchlistResponse])
def list_watchlists(current_user: AuthenticatedUser = Depends(_READ), db: Session = Depends(get_db)) -> list[WatchlistResponse]:
    """The caller's own watchlists (they are private)."""
    return [_out(w) for w in svc.list_for(db, current_user.id)]


@router.post("", response_model=WatchlistResponse, status_code=status.HTTP_201_CREATED)
def create_watchlist(payload: WatchlistRequest, request: Request, current_user: AuthenticatedUser = Depends(_READ),
                     db: Session = Depends(get_db)) -> WatchlistResponse:
    try:
        wl = svc.create(db, db.get(User, current_user.id), _input(payload))
    except svc.WatchlistError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    _audit(db, request, current_user, "watchlist.created", wl)
    db.commit()
    return _out(wl)


@router.get("/{watchlist_id}", response_model=WatchlistResponse)
def get_watchlist(watchlist_id: str, current_user: AuthenticatedUser = Depends(_READ), db: Session = Depends(get_db)) -> WatchlistResponse:
    return _out(_mine(db, current_user, watchlist_id))


@router.put("/{watchlist_id}", response_model=WatchlistResponse)
def update_watchlist(watchlist_id: str, payload: WatchlistRequest, request: Request,
                     current_user: AuthenticatedUser = Depends(_READ), db: Session = Depends(get_db)) -> WatchlistResponse:
    wl = _mine(db, current_user, watchlist_id)
    try:
        svc.update(db, wl, _input(payload))
    except svc.WatchlistError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    _audit(db, request, current_user, "watchlist.updated", wl)
    db.commit()
    db.refresh(wl)
    return _out(wl)


@router.delete("/{watchlist_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_watchlist(watchlist_id: str, request: Request, current_user: AuthenticatedUser = Depends(_READ),
                     db: Session = Depends(get_db)) -> None:
    wl = _mine(db, current_user, watchlist_id)
    _audit(db, request, current_user, "watchlist.deleted", wl)
    db.delete(wl)
    db.commit()


@router.get("/{watchlist_id}/preview", response_model=WatchlistPreview)
def preview_watchlist(watchlist_id: str, current_user: AuthenticatedUser = Depends(_READ),
                      db: Session = Depends(get_db)) -> WatchlistPreview:
    """Events from the last 30 days that match, newest first (at most 20 listed)."""
    wl = _mine(db, current_user, watchlist_id)
    total, rows = svc.preview(db, wl)
    return WatchlistPreview(days=svc.PREVIEW_DAYS, total=total, events=[
        WatchlistMatch(id=e.id, title=e.title, event_type=e.event_type, priority=e.priority,
                       observed_at=e.observed_at, data_origin=e.data_origin) for e in rows])


# --- notifications (the caller's own) ---------------------------------------------------

@notifications_router.get("", response_model=list[NotificationResponse])
def list_my_notifications(unread: bool = False, limit: int = Query(30, ge=1, le=100),
                          category: Optional[Literal["watchlist", "investigation", "security"]] = None,
                          current_user: AuthenticatedUser = Depends(get_current_user),
                          db: Session = Depends(get_db)) -> list[NotificationResponse]:
    """The caller's notifications, newest first; `category` narrows to watchlist matches,
    investigation work (mentions, questions, assignments) or account-security notices."""
    return [NotificationResponse.model_validate(n) for n in
            svc.list_notifications(db, current_user.id, unread_only=unread, limit=limit, category=category)]


def _preferences(user: User) -> NotificationPreferences:
    muted = prefs.muted_kinds(user)
    return NotificationPreferences(options=[
        NotificationOption(kind=k, label=label, description=desc, muted=k in muted)
        for k, (label, desc) in prefs.MUTABLE_KINDS.items()])


@notifications_router.get("/preferences", response_model=NotificationPreferences)
def my_notification_preferences(current_user: AuthenticatedUser = Depends(get_current_user),
                                db: Session = Depends(get_db)) -> NotificationPreferences:
    """Which background notices the caller receives. Mentions, questions, assignments, review
    requests and account-security notices cannot be turned off."""
    return _preferences(db.get(User, current_user.id))


@notifications_router.put("/preferences", response_model=NotificationPreferences)
def update_my_notification_preferences(payload: NotificationPreferencesUpdate,
                                       current_user: AuthenticatedUser = Depends(get_current_user),
                                       db: Session = Depends(get_db)) -> NotificationPreferences:
    user = db.get(User, current_user.id)
    try:
        prefs.set_muted(user, payload.muted)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    db.commit()
    return _preferences(user)


@notifications_router.get("/unread-count", response_model=UnreadCount)
def my_unread_count(current_user: AuthenticatedUser = Depends(get_current_user), db: Session = Depends(get_db)) -> UnreadCount:
    return UnreadCount(unread=svc.unread_count(db, current_user.id))


@notifications_router.post("/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
def read_notification(notification_id: str, current_user: AuthenticatedUser = Depends(get_current_user),
                      db: Session = Depends(get_db)) -> None:
    if not svc.mark_read(db, current_user.id, notification_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    db.commit()


@notifications_router.post("/read-all", response_model=UnreadCount)
def read_all_notifications(current_user: AuthenticatedUser = Depends(get_current_user),
                           db: Session = Depends(get_db)) -> UnreadCount:
    svc.mark_all_read(db, current_user.id)
    db.commit()
    return UnreadCount(unread=0)
