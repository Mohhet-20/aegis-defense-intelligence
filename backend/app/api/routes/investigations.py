from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.api.pagination import paginate
from app.core.tenancy import reject_foreign_ids
from app.models.event import Event
from app.core.security import AuthenticatedUser, Permission, require_permission
from app.db.session import get_db
from app.schemas.common import Page, PageParams
from app.schemas.investigation_workspace import FollowUpRequest
from app.schemas.investigation import (
    CalendarItem,
    TaskProgress,
    InvestigationBulkResult,
    InvestigationBulkUpdate,
    InvestigationCreateRequest,
    InvestigationResponse,
    InvestigationTemplateCreate,
    InvestigationTemplateResponse,
    InvestigationTemplateUpdate,
    InvestigationUpdateRequest,
    MyWorkResponse,
)
from app.services import (
    audit_service, collaboration_notice_service, investigation_bulk_service, investigation_service,
    investigation_list_service, investigation_relations_service, investigation_tasks_service,
    investigation_templates, my_work_service, case_policy_service,
)


router = APIRouter(prefix="/investigations", tags=["investigations"])


def _audit_fields(payload: InvestigationUpdateRequest) -> dict:
    fields = payload.model_dump(mode="json", exclude_none=True)
    if "due_date" in payload.model_fields_set and payload.due_date is None:
        fields["due_date"] = None  # record that it was cleared
    return fields


class ListFilters:
    """The investigations list's filters, shared by the list and its CSV export."""

    def __init__(
        self,
        status_filter: Optional[str] = Query(default=None, alias="status"),
        priority: Optional[str] = Query(default=None),
        q: Optional[str] = Query(default=None, max_length=200),
        tag: Optional[str] = Query(default=None, max_length=50),
        assigned_user_id: Optional[str] = Query(default=None, max_length=36),
        reviewer_user_id: Optional[str] = Query(default=None, max_length=36),
        followed_by_me: bool = Query(default=False, description="Only investigations the caller follows"),
        include_archived: bool = Query(default=False),
        sort_by: str = Query(default="created_at", pattern="^(created_at|updated_at|title|priority|status|due_date)$"),
        sort_dir: str = Query(default="desc", pattern="^(asc|desc)$"),
    ):
        self.values = dict(status=status_filter, priority=priority, q=q, tag=tag, assigned_user_id=assigned_user_id,
                           reviewer_user_id=reviewer_user_id, include_archived=include_archived, sort_by=sort_by,
                           sort_dir=sort_dir)
        self.followed_by_me = followed_by_me

    def query(self, user: AuthenticatedUser):
        return investigation_service.list_investigations_query(
            user.organization_id, user=user, follower_user_id=user.id if self.followed_by_me else None, **self.values)

    def describe(self) -> dict:
        return {k: v for k, v in {**self.values, "followed_by_me": self.followed_by_me}.items() if v not in (None, False)}


@router.get("", response_model=Page[InvestigationResponse])
def list_investigations(
    filters: ListFilters = Depends(),
    page_params: PageParams = Depends(),
    current_user: AuthenticatedUser = Depends(require_permission(Permission.INVESTIGATION_READ)),
    db: Session = Depends(get_db),
) -> Page:
    return paginate(db, filters.query(current_user), page_params.page, page_params.page_size, InvestigationResponse)


@router.get("/export.csv")
def export_list_csv(
    request: Request,
    filters: ListFilters = Depends(),
    current_user: AuthenticatedUser = Depends(require_permission(Permission.INVESTIGATION_EXPORT)),
    db: Session = Depends(get_db),
) -> Response:
    """The list as CSV, with the same filters and sort (up to 5,000 rows; ``X-Truncated: true`` beyond).
    Cells that a spreadsheet would run as a formula are prefixed with '. Audited."""
    text, rows, truncated = investigation_list_service.export_csv(db, filters.query(current_user))
    audit_service.record(
        db, action="investigation.list_export", actor_user_id=current_user.id, organization_id=current_user.organization_id,
        target_type="investigation", target_id=None, request_id=getattr(request.state, "request_id", None),
        context_metadata={"rows": rows, "truncated": truncated, "filters": filters.describe()})
    db.commit()
    return Response(content="\ufeff" + text, media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": 'attachment; filename="investigations.csv"', "X-Truncated": "true" if truncated else "false",
        "Cache-Control": "no-store"})


@router.get("/task-progress", response_model=dict[str, TaskProgress])
def task_progress(
    ids: str = Query(max_length=4000, description="Comma-separated investigation ids (at most 100)"),
    current_user: AuthenticatedUser = Depends(require_permission(Permission.INVESTIGATION_READ)),
    db: Session = Depends(get_db),
) -> dict:
    """Open and done task counts per investigation; ids the caller cannot open are left out."""
    visible = investigation_list_service.visible_ids(db, current_user, investigation_list_service.parse_ids(ids))
    return investigation_list_service.task_progress(db, visible)


@router.get("/calendar", response_model=list[CalendarItem])
def calendar(
    start: date = Query(),
    end: date = Query(),
    mine: bool = Query(default=False, description="Only cases assigned to you and tasks given to you"),
    current_user: AuthenticatedUser = Depends(require_permission(Permission.INVESTIGATION_READ)),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Due dates in a range of at most 62 days: open cases you can see, and open tasks in them."""
    if end < start or (end - start).days >= investigation_list_service.MAX_CALENDAR_DAYS:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail=f"end must be on or after start, at most {investigation_list_service.MAX_CALENDAR_DAYS} days in all")
    return investigation_list_service.calendar(db, current_user, start=start, end=end, mine=mine)


def _template_out(t: investigation_templates.Template) -> InvestigationTemplateResponse:
    return InvestigationTemplateResponse(key=t.key, name=t.name, description=t.description, priority=t.priority,
                                         tags=list(t.tags), purpose=t.purpose, tasks=list(t.tasks),
                                         source=t.source, id=t.id)


def _template_fields(payload, *, partial: bool) -> dict:
    try:
        return investigation_templates.clean_fields(**payload.model_dump(exclude_unset=partial))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.get("/templates", response_model=list[InvestigationTemplateResponse])
def list_templates(
    current_user: AuthenticatedUser = Depends(require_permission(Permission.INVESTIGATION_READ)),
    db: Session = Depends(get_db),
) -> list[InvestigationTemplateResponse]:
    """Starting points for new investigations: the built-in ones, then the organization's own
    (see app/services/investigation_templates.py)."""
    return [_template_out(t) for t in investigation_templates.available(db, current_user.organization_id)]


@router.post("/templates", response_model=InvestigationTemplateResponse, status_code=status.HTTP_201_CREATED)
def create_template(
    payload: InvestigationTemplateCreate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission(Permission.USER_MANAGE)),
    db: Session = Depends(get_db),
) -> InvestigationTemplateResponse:
    """Administrators add a template for their organization (409 on a duplicate name or past 50)."""
    record = investigation_templates.create_record(
        db, current_user.organization_id, actor_user_id=current_user.id,
        request_id=getattr(request.state, "request_id", None), fields=_template_fields(payload, partial=False))
    db.commit()
    return _template_out(investigation_templates.resolve(db, current_user.organization_id, f"org:{record.id}"))


@router.patch("/templates/{template_id}", response_model=InvestigationTemplateResponse)
def update_template(
    template_id: str,
    payload: InvestigationTemplateUpdate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission(Permission.USER_MANAGE)),
    db: Session = Depends(get_db),
) -> InvestigationTemplateResponse:
    """Changes apply to cases created afterwards; existing cases keep what they copied."""
    record = investigation_templates.get_record(db, current_user.organization_id, template_id)
    investigation_templates.update_record(
        db, record, actor_user_id=current_user.id, request_id=getattr(request.state, "request_id", None),
        fields=_template_fields(payload, partial=True))
    db.commit()
    return _template_out(investigation_templates.resolve(db, current_user.organization_id, f"org:{record.id}"))


@router.delete("/templates/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_template(
    template_id: str,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission(Permission.USER_MANAGE)),
    db: Session = Depends(get_db),
) -> Response:
    record = investigation_templates.get_record(db, current_user.organization_id, template_id)
    investigation_templates.delete_record(db, record, actor_user_id=current_user.id,
                                          request_id=getattr(request.state, "request_id", None))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/bulk-update", response_model=InvestigationBulkResult)
def bulk_update_investigations(
    payload: InvestigationBulkUpdate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission(Permission.INVESTIGATION_MANAGE)),
    db: Session = Depends(get_db),
) -> InvestigationBulkResult:
    """Sets priority, assignee or due date, or adds and removes tags, on up to 100 investigations.
    Each is checked and audited on its own; see app/services/investigation_bulk_service.py."""
    result = investigation_bulk_service.bulk_update(
        db, current_user, payload, request_id=getattr(request.state, "request_id", None))
    db.commit()
    return InvestigationBulkResult.model_validate(result)


@router.get("/my-work", response_model=MyWorkResponse)
def my_work(
    current_user: AuthenticatedUser = Depends(require_permission(Permission.INVESTIGATION_READ)),
    db: Session = Depends(get_db),
) -> MyWorkResponse:
    """Investigations assigned to the caller and in progress, investigations waiting for their
    review, and open review questions assigned to them; only what they can currently open."""
    return MyWorkResponse.model_validate(my_work_service.my_work(db, current_user))


@router.post("", response_model=InvestigationResponse, status_code=status.HTTP_201_CREATED)
def create_investigation(
    payload: InvestigationCreateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission(Permission.INVESTIGATION_MANAGE)),
    db: Session = Depends(get_db),
) -> InvestigationResponse:
    data = payload.model_dump()
    template_key = data.pop("template")
    template = None
    if template_key:
        template = investigation_templates.resolve(db, current_user.organization_id, template_key)
        if template is None:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Unknown template")
    if template is not None:
        given = payload.model_fields_set
        if "priority" not in given:
            data["priority"] = template.priority
        data["tags"] = list(dict.fromkeys([*template.tags, *(data.get("tags") or [])]))[:20]
        if not data.get("purpose"):
            data["purpose"] = template.purpose
    if "due_date" not in payload.model_fields_set:
        data["due_date"] = case_policy_service.default_due_date(db, current_user.organization_id, data["priority"])
    reject_foreign_ids(db, Event, current_user.organization_id, data.get("linked_event_ids") or [], "Event")
    if data.get("is_restricted") and not data.get("assigned_user_id"):
        data["assigned_user_id"] = current_user.id  # a restricted case must not lock out its creator
    investigation = investigation_service.create_investigation(
        db, organization_id=current_user.organization_id, actor_user_id=current_user.id, **data
    )
    audit_service.record(
        db, action="investigation.create", actor_user_id=current_user.id, organization_id=current_user.organization_id,
        target_type="investigation", target_id=investigation.id, request_id=getattr(request.state, "request_id", None),
    )
    if template is not None:
        investigation_tasks_service.add_starter_tasks(
            db, investigation, titles=template.tasks, template_key=template.key, actor_user_id=current_user.id,
            request_id=getattr(request.state, "request_id", None))
    collaboration_notice_service.investigation_assigned(
        db, investigation, actor_user_id=current_user.id, assignee_user_id=investigation.assigned_user_id)
    db.commit()
    db.refresh(investigation)
    return InvestigationResponse.model_validate(investigation)


@router.get("/{investigation_id}", response_model=InvestigationResponse)
def get_investigation(
    investigation_id: str,
    current_user: AuthenticatedUser = Depends(require_permission(Permission.INVESTIGATION_READ)),
    db: Session = Depends(get_db),
) -> InvestigationResponse:
    investigation = investigation_service.get_accessible(db, current_user, investigation_id)
    return InvestigationResponse.model_validate(investigation)


@router.patch("/{investigation_id}", response_model=InvestigationResponse)
def update_investigation(
    investigation_id: str,
    payload: InvestigationUpdateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission(Permission.INVESTIGATION_MANAGE)),
    db: Session = Depends(get_db),
) -> InvestigationResponse:
    investigation = investigation_service.get_accessible(db, current_user, investigation_id)
    previous_assignee = investigation.assigned_user_id
    previous_status = investigation.status
    request_id = getattr(request.state, "request_id", None)
    reject_foreign_ids(db, Event, current_user.organization_id, payload.model_dump(exclude_unset=True).get("linked_event_ids") or [], "Event")
    updated = investigation_service.update_investigation(
        db, investigation, actor_user_id=current_user.id, request_id=request_id, **payload.model_dump(exclude_unset=True)
    )
    audit_service.record(
        db, action="investigation.update", actor_user_id=current_user.id, organization_id=current_user.organization_id,
        target_type="investigation", target_id=investigation.id, request_id=request_id,
        context_metadata=_audit_fields(payload),
    )
    if updated.status != previous_status:
        collaboration_notice_service.status_changed(
            db, updated, actor_user_id=current_user.id, from_status=previous_status, to_status=updated.status,
            reason=updated.closure_reason if updated.status == "closed" else payload.closure_reason)
    if updated.assigned_user_id and updated.assigned_user_id != previous_assignee:
        collaboration_notice_service.investigation_assigned(
            db, updated, actor_user_id=current_user.id, assignee_user_id=updated.assigned_user_id)
    db.commit()
    db.refresh(updated)
    return InvestigationResponse.model_validate(updated)


@router.post("/{investigation_id}/follow-up", response_model=InvestigationResponse, status_code=status.HTTP_201_CREATED)
def create_follow_up(
    investigation_id: str,
    payload: FollowUpRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission(Permission.INVESTIGATION_MANAGE)),
    db: Session = Depends(get_db),
) -> InvestigationResponse:
    """Opens a new case that continues this one (see investigation_relations_service.create_follow_up)."""
    original = investigation_service.get_accessible(db, current_user, investigation_id)
    new = investigation_relations_service.create_follow_up(
        db, current_user, original, title=payload.title, copy_open_tasks=payload.copy_open_tasks,
        request_id=getattr(request.state, "request_id", None))
    db.commit()
    db.refresh(new)
    return InvestigationResponse.model_validate(new)
