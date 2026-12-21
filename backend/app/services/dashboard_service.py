from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from app.models.data_source import DataSource
from app.models.event import Event
from app.models.ingestion_job import IngestionJob
from app.models.investigation import Investigation
from app.models.risk_assessment import RiskAssessment
from app.models.sensor import Sensor
from app.schemas.dashboard import DailyCount, DashboardSummaryResponse, PriorityCount

ACTIVITY_WINDOW_DAYS = 14


def build_summary(db: Session, organization_id: str) -> DashboardSummaryResponse:
    """Every number here is a real aggregate query, run at response
    time, against this organization's real rows -- Rule 3."""
    since_24h = datetime.now(timezone.utc) - timedelta(hours=24)

    total_events = db.scalar(select(func.count()).where(Event.organization_id == organization_id)) or 0
    events_last_24h = db.scalar(
        select(func.count()).where(Event.organization_id == organization_id, Event.ingested_at >= since_24h)
    ) or 0
    open_investigations = db.scalar(
        select(func.count()).where(Investigation.organization_id == organization_id, Investigation.status.in_(["open", "active"]))
    ) or 0
    active_sources = db.scalar(
        select(func.count()).where(DataSource.organization_id == organization_id, DataSource.status == "active")
    ) or 0
    active_sensors = db.scalar(
        select(func.count()).where(Sensor.organization_id == organization_id, Sensor.status == "active")
    ) or 0
    pending_risk_reviews = db.scalar(
        select(func.count()).where(RiskAssessment.organization_id == organization_id, RiskAssessment.human_review_status == "pending")
    ) or 0
    ingestion_jobs_last_24h = db.scalar(
        select(func.count()).where(IngestionJob.organization_id == organization_id, IngestionJob.started_at >= since_24h)
    ) or 0
    synthetic_present = db.scalar(
        select(func.count()).where(Event.organization_id == organization_id, Event.data_origin == "synthetic_demo")
    ) or 0

    by_day, by_priority = _activity(db, organization_id)

    return DashboardSummaryResponse(
        total_events=total_events,
        events_last_24h=events_last_24h,
        open_investigations=open_investigations,
        active_sources=active_sources,
        active_sensors=active_sensors,
        pending_risk_reviews=pending_risk_reviews,
        ingestion_jobs_last_24h=ingestion_jobs_last_24h,
        synthetic_data_present=synthetic_present > 0,
        window_days=ACTIVITY_WINDOW_DAYS,
        events_by_day=by_day,
        events_by_priority=by_priority,
    )


def _activity(db: Session, organization_id: str, now: datetime | None = None) -> tuple[list[DailyCount], list[PriorityCount]]:
    """Events per UTC day and per priority over the activity window.

    Day buckets are computed with explicit [start, end) bounds in one
    conditional-sum query rather than a SQL date() cast, so the result is the
    same on SQLite and PostgreSQL whatever the server's session timezone.
    """
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    starts = [today - timedelta(days=ACTIVITY_WINDOW_DAYS - 1 - i) for i in range(ACTIVITY_WINDOW_DAYS)]
    window_start, window_end = starts[0], today + timedelta(days=1)
    in_window = (
        Event.organization_id == organization_id,
        Event.observed_at >= window_start,
        Event.observed_at < window_end,
    )
    per_day_sums = [
        func.coalesce(
            func.sum(case((and_(Event.observed_at >= start, Event.observed_at < start + timedelta(days=1)), 1), else_=0)), 0
        )
        for start in starts
    ]
    per_day = [int(n) for n in db.execute(select(*per_day_sums).where(*in_window)).one()]
    by_day = [DailyCount(date=start.date().isoformat(), count=n) for start, n in zip(starts, per_day)]

    rows = db.execute(
        select(func.coalesce(Event.priority, "unset"), func.count()).where(*in_window).group_by(func.coalesce(Event.priority, "unset"))
    ).all()
    by_priority = sorted((PriorityCount(priority=p, count=n) for p, n in rows), key=lambda r: (-r.count, r.priority))
    return by_day, by_priority
