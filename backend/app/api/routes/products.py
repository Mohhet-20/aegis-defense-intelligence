"""Deception checks on a case, and finished intelligence products with coordination.
See app/services/deception_service.py and product_service.py."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, Permission, require_permission
from app.db.session import get_db
from app.schemas.products import (
    CoordinateRequest, DeceptionCreate, DeceptionOverview, ProductCreate, ProductOut, ProductUpdate, RespondRequest, WithdrawRequest,
)
from app.services import deception_service as decep, investigation_service, product_service as prod

READ = require_permission(Permission.INVESTIGATION_READ)
MANAGE = require_permission(Permission.INVESTIGATION_MANAGE)

case_router = APIRouter(prefix="/investigations", tags=["deception check"])
products_router = APIRouter(prefix="/products", tags=["intelligence products"])


def _rid(request: Request) -> Optional[str]:
    return getattr(request.state, "request_id", None)


@case_router.get("/{investigation_id}/deception-check", response_model=DeceptionOverview)
def deception(investigation_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    """The MOM / POP / MOSES / EVE questions, hints from the case, and every check, newest first."""
    inv = investigation_service.get_accessible(db, user, investigation_id)
    return decep.overview(db, user, inv)


@case_router.post("/{investigation_id}/deception-check", response_model=DeceptionOverview, status_code=status.HTTP_201_CREATED)
def record_deception(investigation_id: str, payload: DeceptionCreate, request: Request, user: AuthenticatedUser = Depends(MANAGE),
                     db: Session = Depends(get_db)):
    inv = investigation_service.get_accessible(db, user, investigation_id)
    decep.record(db, inv, user, answers={k: v.model_dump() for k, v in payload.answers.items()}, summary=payload.summary,
                 request_id=_rid(request))
    db.commit()
    return decep.overview(db, user, inv)


@products_router.get("", response_model=list[ProductOut])
def list_products(status_: Optional[str] = Query(default=None, alias="status"), investigation_id: Optional[str] = None,
                  user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    """Products on cases the caller can open: those waiting for the caller's coordination first."""
    return prod.list_products(db, user, status=status_, investigation_id=investigation_id)


@products_router.post("", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(payload: ProductCreate, request: Request, user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    p = prod.create(db, user, request_id=_rid(request), **payload.model_dump())
    db.commit()
    return prod.one(db, user, p.id)


@products_router.get("/{product_id}", response_model=ProductOut)
def get_product(product_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    return prod.one(db, user, product_id)


@products_router.patch("/{product_id}", response_model=ProductOut)
def update_product(product_id: str, payload: ProductUpdate, request: Request, user: AuthenticatedUser = Depends(MANAGE),
                   db: Session = Depends(get_db)):
    """Edit a draft, or a product in coordination (which starts a new version and asks the coordinators again)."""
    prod.update(db, user, product_id, payload.model_dump(exclude_unset=True), _rid(request))
    db.commit()
    return prod.one(db, user, product_id)


@products_router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(product_id: str, request: Request, user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    prod.delete(db, user, product_id, _rid(request))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@products_router.post("/{product_id}/coordination", response_model=ProductOut)
def coordinate(product_id: str, payload: CoordinateRequest, request: Request, user: AuthenticatedUser = Depends(MANAGE),
               db: Session = Depends(get_db)):
    prod.send_for_coordination(db, user, product_id, payload.user_ids, _rid(request))
    db.commit()
    return prod.one(db, user, product_id)


@products_router.post("/{product_id}/respond", response_model=ProductOut)
def respond(product_id: str, payload: RespondRequest, request: Request, user: AuthenticatedUser = Depends(MANAGE),
            db: Session = Depends(get_db)):
    prod.respond(db, user, product_id, position=payload.position, comment=payload.comment, request_id=_rid(request))
    db.commit()
    return prod.one(db, user, product_id)


@products_router.post("/{product_id}/publish", response_model=ProductOut)
def publish(product_id: str, request: Request, user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    prod.publish(db, user, product_id, _rid(request))
    db.commit()
    return prod.one(db, user, product_id)


@products_router.post("/{product_id}/withdraw", response_model=ProductOut)
def withdraw(product_id: str, payload: WithdrawRequest, request: Request, user: AuthenticatedUser = Depends(MANAGE),
             db: Session = Depends(get_db)):
    prod.withdraw(db, user, product_id, payload.reason, _rid(request))
    db.commit()
    return prod.one(db, user, product_id)


@products_router.get("/{product_id}/export")
def export(product_id: str, request: Request, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    """The product as Markdown, marked top and bottom; audited `product.export`."""
    text, name = prod.markdown(db, user, product_id, _rid(request))
    db.commit()
    return Response(content=text, media_type="text/markdown; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}"'})
