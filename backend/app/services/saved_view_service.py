"""Saved views (app/models/saved_view.py): validation and storage.

Each page names the address parameters a view may keep; anything else is refused, so a saved view
cannot smuggle arbitrary text into a link. Values are kept as given (the page validates them again
when it reads its address, exactly as for a typed or shared link).
"""
from __future__ import annotations

from urllib.parse import parse_qsl, urlencode

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.saved_view import SavedView

PAGES: dict[str, frozenset[str]] = {
    "investigations": frozenset({"q", "status", "priority", "show", "sort"}),
}
MAX_PER_PAGE = 20


def clean_query(page: str, query: str) -> str:
    """Normalises ``a=1&b=2`` (leading ``?`` allowed); raises ValueError on unknown keys."""
    allowed = PAGES[page]
    pairs = parse_qsl(query.lstrip("?"), keep_blank_values=False)
    unknown = sorted({k for k, _ in pairs} - allowed)
    if unknown:
        raise ValueError(f"not a filter of this page: {', '.join(unknown)}; allowed: {', '.join(sorted(allowed))}")
    seen: dict[str, str] = {}
    for k, v in pairs:
        if len(v) > 200:
            raise ValueError(f"{k} is too long")
        seen[k] = v  # last one wins, like the page itself
    return urlencode(sorted(seen.items()))


def list_views(db: Session, owner_user_id: str, page: str) -> list[SavedView]:
    return list(db.scalars(select(SavedView).where(SavedView.owner_user_id == owner_user_id, SavedView.page == page)
                           .order_by(func.lower(SavedView.name))))


def save_view(db: Session, *, organization_id: str, owner_user_id: str, page: str, name: str, query: str) -> SavedView:
    """Creates the view, or replaces the query of the caller's view with the same name."""
    existing = db.scalar(select(SavedView).where(SavedView.owner_user_id == owner_user_id, SavedView.page == page,
                                                 func.lower(SavedView.name) == name.lower()))
    if existing is not None:
        existing.query = query
        existing.name = name
        db.flush()
        return existing
    count = db.scalar(select(func.count()).select_from(SavedView)
                      .where(SavedView.owner_user_id == owner_user_id, SavedView.page == page)) or 0
    if count >= MAX_PER_PAGE:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail=f"You can keep at most {MAX_PER_PAGE} views for this page; delete one first.")
    view = SavedView(organization_id=organization_id, owner_user_id=owner_user_id, page=page, name=name, query=query)
    db.add(view)
    db.flush()
    return view


def get_own(db: Session, owner_user_id: str, view_id: str) -> SavedView:
    view = db.get(SavedView, view_id)
    if view is None or view.owner_user_id != owner_user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved view not found")
    return view
