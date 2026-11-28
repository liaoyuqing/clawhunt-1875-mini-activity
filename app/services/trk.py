"""Read-only repository over the S3-TRK daily aggregation tables.

The aggregator is only allowed to read the rolled-up daily tables. The raw event
table (s3_trk_event_raw) is never touched here, which is what the guard test
asserts through SQLAlchemy's before_cursor_execute hook.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import TrkDailySummary, TrkHallDaily, TrkPageDaily


@dataclass(frozen=True)
class CompanyDay:
    company_id: str
    active_contacts: int
    mini_events: int


class TrkRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def company_activity(self, site_id: str, start: date, end: date) -> list[CompanyDay]:
        """Per-company totals of the daily summary inside the inclusive window."""
        stmt = (
            select(
                TrkDailySummary.company_id,
                func.sum(TrkDailySummary.active_contacts),
                func.sum(TrkDailySummary.mini_events),
            )
            .where(
                TrkDailySummary.site_id == site_id,
                TrkDailySummary.stat_date >= start,
                TrkDailySummary.stat_date <= end,
            )
            .group_by(TrkDailySummary.company_id)
        )
        return [
            CompanyDay(company_id=row[0], active_contacts=int(row[1] or 0), mini_events=int(row[2] or 0))
            for row in self._session.execute(stmt)
        ]

    def daily_totals(self, site_id: str, start: date, end: date) -> dict[date, tuple[int, int]]:
        """Per-day (distinct active contacts, distinct active companies)."""
        stmt = (
            select(
                TrkDailySummary.stat_date,
                func.sum(TrkDailySummary.active_contacts),
                func.count(func.distinct(TrkDailySummary.company_id)),
            )
            .where(
                TrkDailySummary.site_id == site_id,
                TrkDailySummary.stat_date >= start,
                TrkDailySummary.stat_date <= end,
            )
            .group_by(TrkDailySummary.stat_date)
        )
        return {row[0]: (int(row[1] or 0), int(row[2] or 0)) for row in self._session.execute(stmt)}

    def hall_funnel(self, site_id: str, start: date, end: date) -> tuple[int, int]:
        stmt = (
            select(func.sum(TrkHallDaily.exposure), func.sum(TrkHallDaily.conversion))
            .where(
                TrkHallDaily.site_id == site_id,
                TrkHallDaily.stat_date >= start,
                TrkHallDaily.stat_date <= end,
            )
        )
        row = self._session.execute(stmt).one()
        return int(row[0] or 0), int(row[1] or 0)

    def page_views(self, site_id: str, start: date, end: date) -> list[tuple[str, int, int]]:
        stmt = (
            select(TrkPageDaily.route, func.sum(TrkPageDaily.pv), func.sum(TrkPageDaily.uv))
            .where(
                TrkPageDaily.site_id == site_id,
                TrkPageDaily.stat_date >= start,
                TrkPageDaily.stat_date <= end,
            )
            .group_by(TrkPageDaily.route)
        )
        return [(row[0], int(row[1] or 0), int(row[2] or 0)) for row in self._session.execute(stmt)]
