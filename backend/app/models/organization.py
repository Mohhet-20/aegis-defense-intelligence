from __future__ import annotations

from typing import Optional

from sqlalchemy import Boolean, Integer, String, false
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

ORGANIZATION_STATUSES = ("active", "suspended")


class Organization(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    # Comma-separated role names whose members must use two-factor sign-in
    # (app/services/security_policy_service.py). Empty: two-factor stays opt-in.
    mfa_required_roles: Mapped[str] = mapped_column(String(200), nullable=False, default="", server_default="")
    # Separation of duties: when true, an assessment's author cannot publish it
    # (assessment_service.update_assessment; GET/PUT /organization/review-policy).
    assessment_two_person_publish: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    # Case policy (app/services/case_policy_service.py; GET/PUT /organization/case-policy):
    # default due date, in days from creation, for a new investigation of each priority (None: no default),
    # and whether an investigation with open tasks may be closed.
    due_days_low: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    due_days_normal: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    due_days_high: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    due_days_urgent: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    close_requires_tasks_done: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    # Case policy: an investigation with an open devil's-advocate challenge may not be closed.
    close_requires_challenges_answered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
