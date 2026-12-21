"""Investigation workspace tables.

Everything here is org-scoped. History tables (status history, integrity
checks, note revisions) are append-only: no service updates or deletes them.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from sqlalchemy import JSON, Date, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, OrgScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import UTCDateTime

MEMBER_ROLES = ("reviewer", "member")  # the owner is Investigation.assigned_user_id
LINK_RECORD_TYPES = (
    "event", "observation", "assessment", "data_source", "sensor",
    "media_asset", "evidence", "detection_result", "track",
)
INTEGRITY_RESULTS = ("match", "mismatch", "original_unavailable", "no_recorded_hash", "not_file_backed")
NOTE_KINDS = ("observed_fact", "analyst_interpretation", "hypothesis", "review_question")
NOTE_RESOLUTION_STATUSES = ("open", "resolved", "wont_address")


class InvestigationMember(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "investigation_members"
    __table_args__ = (UniqueConstraint("investigation_id", "user_id", name="uq_investigation_member"),)

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="member")
    added_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class InvestigationTask(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    """A checklist item inside an investigation, optionally assigned and dated. Changes are audited."""
    __tablename__ = "investigation_tasks"

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    assignee_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    done_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    done_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class InvestigationTemplateRecord(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    """A starting point for new investigations that an administrator defined for their organization,
    offered next to the built-in ones (app/services/investigation_templates.py). Cases created from it
    copy its values; editing or deleting it later does not change them. Changes are audited."""
    __tablename__ = "investigation_templates"
    __table_args__ = (UniqueConstraint("organization_id", "name", name="uq_investigation_template_name"),)

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="normal")
    tags: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    purpose: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    tasks: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


RELATION_KINDS = ("related", "duplicate", "follow_up")


class InvestigationRelation(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    """A link between two investigations of one organization. ``related`` is symmetric; ``duplicate``
    reads "from duplicates to" and ``follow_up`` "from follows up to". One link per pair, either way
    round. Each side is shown only to people who can open the other case. Changes are audited."""
    __tablename__ = "investigation_relations"
    __table_args__ = (UniqueConstraint("from_investigation_id", "to_investigation_id", name="uq_investigation_relation"),)

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    from_investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    to_investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="related")
    note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    created_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class InvestigationFollower(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    """Someone who asked to hear about an investigation's notes and status changes. Personal and
    reversible, so not audited; access is checked again whenever a notice is sent."""
    __tablename__ = "investigation_followers"
    __table_args__ = (UniqueConstraint("investigation_id", "user_id", name="uq_investigation_follower"),)

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)


class InvestigationStatusHistory(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    """Append-only: one row per lifecycle transition."""
    __tablename__ = "investigation_status_history"

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    from_status: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)
    changed_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class InvestigationLink(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    """A reference from an investigation to an existing record (never a copy)."""
    __tablename__ = "investigation_links"
    __table_args__ = (
        UniqueConstraint("investigation_id", "record_type", "record_id", name="uq_investigation_link"),
        Index("ix_investigation_links_record", "organization_id", "record_type", "record_id"),
    )

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    record_type: Mapped[str] = mapped_column(String(30), nullable=False)
    record_id: Mapped[str] = mapped_column(String(36), nullable=False)
    note: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    linked_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class EvidenceIntegrityCheck(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    """Append-only result of comparing stored bytes with the recorded hash.

    A `match` means the bytes currently in storage hash to the value that was
    recorded. It does not show who created the file, that it is authentic, or
    that its contents are true."""
    __tablename__ = "evidence_integrity_checks"

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    evidence_id: Mapped[str] = mapped_column(String(36), ForeignKey("evidence_items.id", ondelete="CASCADE"), nullable=False, index=True)
    result: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    algorithm: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    recorded_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    computed_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    detail: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    checked_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class InvestigationNote(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "investigation_notes"

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    evidence_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("evidence_items.id", ondelete="SET NULL"), nullable=True, index=True)
    parent_note_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("investigation_notes.id", ondelete="CASCADE"), nullable=True, index=True)
    note_kind: Mapped[str] = mapped_column(String(30), nullable=False, default="analyst_interpretation", index=True)
    body: Mapped[str] = mapped_column(String(8000), nullable=False)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    category: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    author_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    assignee_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resolution_status: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    resolved_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    # Optimistic concurrency token; incremented on every edit.
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # Pinned notes are shown first, and on the case's Overview (at most 5 per investigation).
    pinned_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    pinned_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class InvestigationNoteRevision(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    """Append-only: the full content of every version of a note."""
    __tablename__ = "investigation_note_revisions"
    __table_args__ = (UniqueConstraint("note_id", "version", name="uq_note_revision_version"),)

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    note_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigation_notes.id", ondelete="CASCADE"), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    note_kind: Mapped[str] = mapped_column(String(30), nullable=False)
    body: Mapped[str] = mapped_column(String(8000), nullable=False)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    changed_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    change_summary: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
