"""The six calculations behind the mini-program activity panel.

Every function takes an open session and a resolved window, and returns plain
JSON-ready data. The ratio helper is the single place that rounds, so the API and
the hand calculation in tools/handcalc.py agree to the last digit.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.metrics.period import TREND_WINDOW_DAYS, Window
from app.models import Contact, Interaction, MemberCompany, TrkDailySummary
from app.services.crm import VALID_INTERACTION_TYPES, CrmRepository
from app.services.trk import TrkRepository

SCALE = Decimal("0.0001")


def ratio(numerator: int, denominator: int) -> float | None:
    """Round half up to four decimals; an empty denominator is not an error."""
    if denominator == 0:
        return None
    value = (Decimal(numerator) / Decimal(denominator)).quantize(SCALE, rounding=ROUND_HALF_UP)
    return float(value)


def _block(numerator: int, denominator: int, unit: str, code: str) -> dict:
    return {
        "code": code,
        "value": ratio(numerator, denominator),
        "numerator": numerator,
        "denominator": denominator,
        "unit": unit,
    }


def cert_coverage(session: Session, site_id: str, window: Window) -> dict:
    """MC-001: verified contacts over all contacts of the site's member companies."""
    coverage = CrmRepository(session).contact_coverage(site_id)
    block = _block(coverage.verified, coverage.total, "ratio", "MC-001")
    if block["value"] is None:
        block["note"] = "no contact in scope"
    return block


def _active_companies(session: Session, site_id: str, window: Window) -> set[str]:
    """Union of mini-program activity and CRM offline contact, never an intersection."""
    trk = TrkRepository(session)
    crm = CrmRepository(session)
    index = crm.company_index(site_id)
    mini = {
        index[row.company_id]
        for row in trk.company_activity(site_id, window.start, window.end)
        if row.company_id in index
    }
    offline = crm.offline_companies(site_id, window.start, window.end)
    return mini | offline


def monthly_active(session: Session, site_id: str, window: Window) -> dict:
    """MC-002: member companies with mini-program or offline interaction inside the window."""
    active = _active_companies(session, site_id, window)
    total = len(CrmRepository(session).member_companies(site_id))
    block = _block(len(active), total, "ratio", "MC-002")
    block["members"] = sorted(active)
    if block["value"] is None:
        block["note"] = "no member company in scope"
    return block


def mau_source_breakdown(session: Session, site_id: str, window: Window) -> dict[str, list[str]]:
    """Which evidence source put each active company into the numerator."""
    trk = TrkRepository(session)
    crm = CrmRepository(session)
    index = crm.company_index(site_id)
    mini = {
        index[row.company_id]
        for row in trk.company_activity(site_id, window.start, window.end)
        if row.company_id in index
    }
    offline = crm.offline_companies(site_id, window.start, window.end)
    breakdown: dict[str, list[str]] = {}
    for code in mini | offline:
        sources = []
        if code in mini:
            sources.append("mini_program")
        if code in offline:
            sources.append("crm_offline")
        breakdown[code] = sources
    return breakdown


def trend(session: Session, site_id: str, window: Window) -> list[dict]:
    """MC-003: daily active contacts plus the trailing-30-day active company count."""
    trk = TrkRepository(session)
    daily = trk.daily_totals(site_id, window.start, window.end)

    company_days = session.execute(
        select(TrkDailySummary.company_id, TrkDailySummary.stat_date).where(
            TrkDailySummary.site_id == site_id,
            TrkDailySummary.stat_date >= window.start - timedelta(days=TREND_WINDOW_DAYS),
            TrkDailySummary.stat_date <= window.end,
            TrkDailySummary.active_contacts > 0,
        )
    ).all()
    offline_days = session.execute(
        select(MemberCompany.company_code, Interaction.occurred_on)
        .join(Interaction, Interaction.company_id == MemberCompany.id)
        .where(
            Interaction.site_id == site_id,
            Interaction.deleted_at.is_(None),
            Interaction.interaction_type.in_(VALID_INTERACTION_TYPES),
            Interaction.occurred_on >= window.start - timedelta(days=TREND_WINDOW_DAYS),
            Interaction.occurred_on <= window.end,
            MemberCompany.deleted_at.is_(None),
        )
    ).all()

    seen: dict[date, set[str]] = {}
    for company_id, stat_date in company_days:
        seen.setdefault(stat_date, set()).add(company_id)
    for company_code, occurred_on in offline_days:
        seen.setdefault(occurred_on, set()).add(company_code)

    points = []
    cursor = window.start
    while cursor <= window.end:
        rolling: set[str] = set()
        for offset in range(TREND_WINDOW_DAYS):
            rolling |= seen.get(cursor - timedelta(days=offset), set())
        contacts = daily.get(cursor, (0, 0))[0]
        points.append({"date": cursor.isoformat(), "dau": contacts, "mau": len(rolling)})
        cursor += timedelta(days=1)
    return points


def hall_conversion(session: Session, site_id: str, window: Window) -> dict:
    """MC-004: valid conversions over hall exposures."""
    exposure, conversion = TrkRepository(session).hall_funnel(site_id, window.start, window.end)
    block = _block(conversion, exposure, "ratio", "MC-004")
    if block["value"] is None:
        block["note"] = "no hall exposure in window"
    return block


def event_attendance(session: Session, site_id: str, window: Window) -> dict:
    """MC-005: attendees over sign-ups of the events held in the window."""
    registered, attended = CrmRepository(session).event_attendance(site_id, window.start, window.end)
    block = _block(attended, registered, "ratio", "MC-005")
    block.update({"attended": attended, "registered": registered})
    if block["value"] is None:
        block["note"] = "no registration in window"
    return block


def top_pages(session: Session, site_id: str, window: Window, limit: int = 10) -> list[dict]:
    """MC-006: top routes by page view, ties broken by route name for reproducibility."""
    rows = TrkRepository(session).page_views(site_id, window.start, window.end)
    ordered = sorted(rows, key=lambda item: (-item[1], item[0]))
    return [{"route": route, "pv": pv, "uv": uv, "rank": index + 1}
            for index, (route, pv, uv) in enumerate(ordered[:limit])]
