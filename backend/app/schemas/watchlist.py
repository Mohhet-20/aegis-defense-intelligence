from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class WatchlistRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    keywords: str = Field(default="", max_length=200)
    priorities: list[str] = Field(default_factory=list, max_length=6)
    event_types: list[str] = Field(default_factory=list, max_length=20)
    source_id: Optional[str] = Field(default=None, max_length=36)
    is_active: bool = True


class WatchlistResponse(BaseModel):
    id: str
    name: str
    keywords: str
    priorities: list[str]
    event_types: list[str]
    source_id: Optional[str]
    is_active: bool
    match_count: int
    last_matched_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime


class WatchlistMatch(BaseModel):
    id: str
    title: str
    event_type: str
    priority: Optional[str]
    observed_at: datetime
    data_origin: str


class WatchlistPreview(BaseModel):
    days: int
    total: int
    events: list[WatchlistMatch]


class NotificationResponse(BaseModel):
    id: str
    kind: str
    title: str
    body: Optional[str]
    link: str
    watchlist_id: Optional[str]
    event_id: Optional[str]
    created_at: datetime
    read_at: Optional[datetime]

    model_config = {"from_attributes": True}


class NotificationOption(BaseModel):
    kind: str
    label: str
    description: str
    muted: bool


class NotificationPreferences(BaseModel):
    """Background notices you can turn off; everything else is always delivered."""
    options: list[NotificationOption]


class NotificationPreferencesUpdate(BaseModel):
    muted: list[str] = Field(default_factory=list, max_length=20)


class UnreadCount(BaseModel):
    unread: int
