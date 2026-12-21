from __future__ import annotations

from pydantic import BaseModel


class DailyCount(BaseModel):
    date: str  # UTC calendar day, YYYY-MM-DD
    count: int


class PriorityCount(BaseModel):
    priority: str  # the event's triage priority, or "unset" when none was derived
    count: int


class DashboardSummaryResponse(BaseModel):
    """Every field below is a real COUNT()/aggregate query against the
    real database at response time -- never a hardcoded figure
    (Rule 3; Section 11 "do not invent metrics")."""

    total_events: int
    events_last_24h: int
    open_investigations: int
    active_sources: int
    active_sensors: int
    pending_risk_reviews: int
    ingestion_jobs_last_24h: int
    synthetic_data_present: bool
    # Activity over the last `window_days` UTC days (today included), by the
    # time each event was observed -- one entry per day, zero days included,
    # oldest first. The priority mix covers the same events.
    window_days: int
    events_by_day: list[DailyCount]
    events_by_priority: list[PriorityCount]
