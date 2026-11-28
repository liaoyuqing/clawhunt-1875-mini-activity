"""Stub of the S3-TRK (tracking) service.

Real integration point: the upstream writer of the daily summary tables. The panel
reads the following tables and never the raw event stream:

* production table  : trk_daily_summary      (site_id, company_id, stat_date, active_contacts, mini_events)
* page level        : trk_page_daily         (site_id, route, stat_date, pv, uv)
* hall funnel       : trk_hall_daily         (site_id, stat_date, exposure, conversion)
* raw stream, unused: s3_trk_event_raw       (event level, not queried by this service)
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

UPSTREAM = "S3-TRK"
DAILY_TABLES = ("trk_daily_summary", "trk_page_daily", "trk_hall_daily")


@dataclass(frozen=True)
class DailyRow:
    site_id: str
    company_id: str
    stat_date: date
    active_contacts: int
    mini_events: int


def fetch_daily_rows(site_id: str, start: date, end: date) -> list[DailyRow]:
    """Reserved for the upstream pull; the delivered build reads the tables directly."""
    raise NotImplementedError("the panel reads trk_daily_summary directly in this build")
