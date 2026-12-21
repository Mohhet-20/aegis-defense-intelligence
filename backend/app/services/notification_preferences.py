"""Which notifications a person has chosen not to receive.

Only background updates can be muted: notes in a followed investigation, status changes, and being
added to an investigation. Things addressed to you personally (mentions, review questions,
assignments, review requests) and account-security notices are always delivered, because missing
one would leave work or a warning unseen. Watchlist matches are controlled by pausing the watchlist.
"""
from __future__ import annotations

from typing import Iterable

from app.models.user import User

MUTABLE_KINDS: dict[str, tuple[str, str]] = {
    "investigation_activity": ("New notes in investigations you follow",
                               "Someone else adds a note to a case you follow."),
    "investigation_status": ("Investigation status changes",
                             "A case you are assigned to, a member of or follow is closed, archived, reopened or sent for review."),
    "investigation_member": ("Added to an investigation",
                             "Someone adds you as a member of a case."),
}


def muted_kinds(user: User) -> set[str]:
    return {k for k in (user.muted_notification_kinds or "").split(",") if k in MUTABLE_KINDS}


def is_muted(user: User, kind: str) -> bool:
    return kind in muted_kinds(user)


def set_muted(user: User, kinds: Iterable[str]) -> list[str]:
    """Replaces the muted set. Raises ValueError naming any kind that cannot be muted."""
    wanted = list(dict.fromkeys(kinds))
    bad = [k for k in wanted if k not in MUTABLE_KINDS]
    if bad:
        raise ValueError(f"These notifications cannot be muted: {', '.join(sorted(bad))}")
    ordered = [k for k in MUTABLE_KINDS if k in wanted]
    user.muted_notification_kinds = ",".join(ordered)
    return ordered
