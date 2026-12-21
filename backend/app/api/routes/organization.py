"""Organization-wide settings an administrator controls: the two-factor, review and case policies."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, Permission, require_permission
from app.db.session import get_db
from app.models.user import User
from app.models.organization import Organization
from app.schemas.auth import CasePolicy, ReviewPolicy, RoleMfaCoverage, SecurityPolicyResponse, SecurityPolicyUpdate
from app.services import audit_service, case_policy_service, mfa_service, security_policy_service

router = APIRouter(prefix="/organization", tags=["organization"])


def _policy(db: Session, organization_id: str) -> SecurityPolicyResponse:
    return SecurityPolicyResponse(
        mfa_required_roles=security_policy_service.required_roles(db, organization_id),
        coverage=[RoleMfaCoverage(**c.__dict__) for c in security_policy_service.coverage(db, organization_id)],
    )


@router.get("/security-policy", response_model=SecurityPolicyResponse)
def get_security_policy(
    current_user: AuthenticatedUser = Depends(require_permission(Permission.USER_MANAGE)),
    db: Session = Depends(get_db),
) -> SecurityPolicyResponse:
    """Which roles must use two-factor sign-in, and per role how many active users have it on."""
    return _policy(db, current_user.organization_id)


@router.put("/security-policy", response_model=SecurityPolicyResponse)
def update_security_policy(
    payload: SecurityPolicyUpdate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission(Permission.USER_MANAGE)),
    db: Session = Depends(get_db),
) -> SecurityPolicyResponse:
    """Sets the roles that must use two-factor sign-in. Members of those roles without it are
    limited to the setup screen from their next sign-in or token refresh (within one
    access-token lifetime). An administrator must have two-factor on before requiring it of
    their own role, so saving the policy can never strand the person saving it."""
    org_id = current_user.organization_id
    before = security_policy_service.required_roles(db, org_id)
    me = db.get(User, current_user.id)
    if me.role in payload.mfa_required_roles and me.role not in before and not mfa_service.is_enabled(db, me.id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Turn on two-factor sign-in for your own account (My account) before requiring it of your role.",
        )
    try:
        after = security_policy_service.set_required_roles(db, org_id, payload.mfa_required_roles)
    except security_policy_service.PolicyError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    if after != before:
        audit_service.record(
            db, action="org.security_policy_updated", actor_user_id=current_user.id, organization_id=org_id,
            target_type="organization", target_id=org_id, request_id=getattr(request.state, "request_id", None),
            context_metadata={"mfa_required_roles": {"before": before, "after": after}},
        )
    db.commit()
    return _policy(db, org_id)


@router.get("/review-policy", response_model=ReviewPolicy)
def get_review_policy(
    current_user: AuthenticatedUser = Depends(require_permission(Permission.ASSESSMENT_READ)),
    db: Session = Depends(get_db),
) -> ReviewPolicy:
    """Whether an assessment's author is barred from publishing it (readable by anyone who can
    read assessments, so the page can explain why Publish is not offered)."""
    org = db.get(Organization, current_user.organization_id)
    return ReviewPolicy(assessment_publish_requires_second_person=bool(org and org.assessment_two_person_publish))


@router.put("/review-policy", response_model=ReviewPolicy)
def update_review_policy(
    payload: ReviewPolicy,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission(Permission.USER_MANAGE)),
    db: Session = Depends(get_db),
) -> ReviewPolicy:
    """Turns the two-person publishing rule on or off; audited with before and after."""
    org = db.get(Organization, current_user.organization_id)
    before = bool(org.assessment_two_person_publish)
    after = payload.assessment_publish_requires_second_person
    if after != before:
        org.assessment_two_person_publish = after
        audit_service.record(
            db, action="org.review_policy_updated", actor_user_id=current_user.id, organization_id=org.id,
            target_type="organization", target_id=org.id, request_id=getattr(request.state, "request_id", None),
            context_metadata={"assessment_publish_requires_second_person": {"before": before, "after": after}},
        )
    db.commit()
    return ReviewPolicy(assessment_publish_requires_second_person=after)


@router.get("/case-policy", response_model=CasePolicy)
def get_case_policy(
    current_user: AuthenticatedUser = Depends(require_permission(Permission.INVESTIGATION_READ)),
    db: Session = Depends(get_db),
) -> CasePolicy:
    """Default due dates by priority and the close rule (readable by anyone who can read investigations,
    so the new-case form can show the default and a case can explain why it cannot be closed)."""
    return CasePolicy(**case_policy_service.get(db, current_user.organization_id))


@router.put("/case-policy", response_model=CasePolicy)
def update_case_policy(
    payload: CasePolicy,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission(Permission.USER_MANAGE)),
    db: Session = Depends(get_db),
) -> CasePolicy:
    """Replaces the case policy; audited with before and after. Existing due dates do not move."""
    before = case_policy_service.get(db, current_user.organization_id)
    after = case_policy_service.set_policy(db, current_user.organization_id, due_days=payload.due_days,
                                           close_requires_tasks_done=payload.close_requires_tasks_done,
                                           close_requires_challenges_answered=payload.close_requires_challenges_answered)
    if after != before:
        audit_service.record(
            db, action="org.case_policy_updated", actor_user_id=current_user.id, organization_id=current_user.organization_id,
            target_type="organization", target_id=current_user.organization_id, request_id=getattr(request.state, "request_id", None),
            context_metadata={"before": before, "after": after})
    db.commit()
    return CasePolicy(**after)
