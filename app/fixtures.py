"""Load the fictional data set into the schema.

The CSVs under tests/fixtures/mini_activity/ are the single source of truth: the
hand calculation in tools/handcalc.py reads the same files, so an agreeing result
is real evidence rather than a tautology.
"""
from __future__ import annotations

import csv
import os
from datetime import date, datetime

from app.models import (
    Contact, Event, EventRegistration, Interaction, MemberCompany, Site,
    TrkDailySummary, TrkHallDaily, TrkPageDaily, RawEvent,
)

FIXTURES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "fixtures", "mini_activity")
ANCHOR = date(2026, 11, 28)
SITES = ("S-1001", "S-1002", "S-1003")


def rows(name: str) -> list[dict[str, str]]:
    with open(os.path.join(FIXTURES, name), encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _stamp(value: str) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _id(code: str) -> str:
    return "id-" + code


def seed(session) -> None:
    """Insert the whole fictional data set and commit."""
    now = datetime(2026, 11, 28, 8, 0, 0)
    for site_id in SITES:
        session.add(Site(id=_id("SITE-" + site_id), org_id="org-demo", site_id=site_id,
                         name="会员空间 " + site_id, created_at=now, updated_at=now))

    for row in rows("member_company.csv"):
        session.add(MemberCompany(
            id=_id(row["company_code"]), org_id="org-demo", site_id=row["site_id"],
            company_code=row["company_code"], name=row["name"], status=row["status"],
            created_at=now, updated_at=now, deleted_at=_stamp(row["deleted_at"]),
        ))
    session.flush()

    counters: dict[str, int] = {}
    for row in rows("contact.csv"):
        counters[row["company_code"]] = counters.get(row["company_code"], 0) + 1
        verified_at = datetime(2026, 9, 1, 12, 0, 0) if row["verified"] == "yes" else None
        session.add(Contact(
            id="%s-CT%02d" % (row["company_code"], counters[row["company_code"]]),
            org_id="org-demo", site_id=row["site_id"], company_id=_id(row["company_code"]),
            display_name=row["display_name"], verified_at=verified_at, status=row["status"],
            created_at=now, updated_at=now, deleted_at=_stamp(row["deleted_at"]),
        ))

    seen_daily: dict[str, int] = {}
    for row in rows("trk_daily.csv"):
        seen_daily[row["company_code"]] = seen_daily.get(row["company_code"], 0) + 1
        session.add(TrkDailySummary(
            id="TRK-%s-%s-%04d" % (row["site_id"], row["company_code"], seen_daily[row["company_code"]]),
            site_id=row["site_id"], company_id=_id(row["company_code"]),
            stat_date=date.fromisoformat(row["stat_date"]),
            active_contacts=int(row["active_contacts"]), mini_events=int(row["mini_events"]),
        ))

    for position, row in enumerate(rows("crm_interaction.csv"), start=1):
        session.add(Interaction(
            id="INT-%04d" % position, org_id="org-demo", site_id=row["site_id"],
            company_id=_id(row["company_code"]), interaction_type=row["interaction_type"],
            occurred_on=date.fromisoformat(row["occurred_on"]), created_at=now, updated_at=now,
            deleted_at=_stamp(row["deleted_at"]),
        ))

    counter = 0
    for row in rows("trk_page.csv"):
        counter += 1
        session.add(TrkPageDaily(
            id="PAGE-%s-%05d" % (row["site_id"], counter),
            site_id=row["site_id"], route=row["route"], stat_date=date.fromisoformat(row["stat_date"]),
            pv=int(row["pv"]), uv=int(row["uv"]),
        ))

    for row in rows("trk_hall.csv"):
        session.add(TrkHallDaily(
            id="HALL-%s-%s" % (row["site_id"], row["stat_date"]), site_id=row["site_id"],
            stat_date=date.fromisoformat(row["stat_date"]),
            exposure=int(row["exposure"]), conversion=int(row["conversion"]),
        ))

    titles: dict[str, str] = {}
    for position, row in enumerate(rows("event_registration.csv"), start=1):
        title = row["event_title"]
        if title not in titles:
            titles[title] = "id-EVENT-%02d" % (len(titles) + 1)
            session.add(Event(
                id=titles[title], org_id="org-demo", site_id=row["site_id"], title=title,
                held_on=date.fromisoformat(row["held_on"]), created_at=now, updated_at=now,
            ))
        session.add(EventRegistration(
            id="REG-%04d" % position, org_id="org-demo", site_id=row["site_id"],
            event_id=titles[title], contact_id="REG-%04d" % position,
            registered_on=date.fromisoformat(row["held_on"]),
            attended=row["attended"] == "yes", created_at=now, updated_at=now,
        ))

    for position, row in enumerate(rows("trk_event_raw.csv"), start=1):
        session.add(RawEvent(
            id="RAW-%04d" % position, site_id=row["site_id"], contact_id=_id(row["company_code"]),
            route=row["route"], event_name=row["event_name"],
            occurred_at=datetime.fromisoformat(row["occurred_at"]),
        ))

    session.commit()
