"""Generate the fictional data set used by the delivered tests.

All names and identifiers are invented. The CSVs are committed, so the API tests
and the independent hand calculation in tools/handcalc.py read byte-identical
input.

Composition of site S-1001 (120 active member companies):

  C-0001 .. C-0009   active on both sources inside the last 30 days   (9)
  C-0010 .. C-0024   offline CRM interaction only, zero mini events  (15)
  C-0025 .. C-0077   mini-program activity only                      (53)
  C-0078 .. C-0090   mini-program activity 40 to 80 days ago         (13)
  C-0091 .. C-0100   CRM interaction 45 to 85 days ago               (10)
  C-0101 .. C-0120   no evidence of any kind                         (20)

Inside the 30-day window that gives 62 mini-active companies, 24 offline-active
companies with an intersection of 9, so a correct union answer is 77 while a join
intersection would answer 9 - which is exactly the failure mode the acceptance
case targets.

Contacts: 460 rows in scope, 300 of them verified, plus 12 invalid and 8 soft
deleted rows that must be filtered out before the division.
"""
from __future__ import annotations

import csv
import os
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.abspath(os.path.join(HERE, "..", "tests", "fixtures", "mini_activity"))

ANCHOR = date(2026, 11, 28)
FIRST_DAY = date(2026, 7, 25)
SITE = "S-1001"
SITE_SECOND = "S-1003"

ACTIVE = ["C-%04d" % index for index in range(1, 121)]
DELETED = ["C-0121", "C-0122", "C-0123", "C-0124"]
ARCHIVED = ["C-0125", "C-0126"]

BOTH = ACTIVE[0:9]
OFFLINE_ONLY = ACTIVE[9:24]
MINI_ONLY = ACTIVE[24:77]
MINI_OLD = ACTIVE[77:90]
OFFLINE_OLD = ACTIVE[90:100]
INERT = ACTIVE[100:120]

ROUTES = [
    "/pages/home/index",
    "/pages/hall/index",
    "/pages/hall/detail",
    "/pages/event/index",
    "/pages/event/detail",
    "/pages/member/index",
    "/pages/kb/index",
    "/pages/course/index",
    "/pages/company/index",
    "/pages/notice/index",
    "/pages/jobs/index",
    "/pages/space/index",
]
# These two routes carry identical page views so the ordering test can prove the
# deterministic route-name tie break.
TIE_ROUTES = ("/pages/jobs/index", "/pages/notice/index")


def span() -> list[date]:
    return [FIRST_DAY + timedelta(days=offset) for offset in range((ANCHOR - FIRST_DAY).days + 1)]


def age(day: date) -> int:
    return (ANCHOR - day).days


def write(name: str, header: list[str], rows: list[list[str]]) -> int:
    with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)
    print("%-26s %5d rows" % (name, len(rows)))
    return len(rows)


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    days = span()

    companies: list[list[str]] = []
    for code in ACTIVE:
        companies.append([code, SITE, "会员企业 " + code[2:], "active", ""])
    for code in ("C-0901", "C-0902"):
        companies.append([code, SITE_SECOND, "会员企业 " + code[2:], "active", ""])
    # S-1004 exists only to exercise the empty-denominator path: one member
    # company, no contact row at all.
    companies.append(["C-0903", "S-1004", "会员企业 0903", "active", ""])
    for code in DELETED:
        companies.append([code, SITE, "会员企业 " + code[2:], "active", "2026-09-30 10:00:00"])
    for code in ARCHIVED:
        companies.append([code, SITE, "会员企业 " + code[2:], "archived", ""])
    write("member_company.csv", ["company_code", "site_id", "name", "status", "deleted_at"], companies)

    contacts: list[list[str]] = []
    serial = 0
    for position, code in enumerate(ACTIVE):
        for _ in range(4 if position < 100 else 3):
            serial += 1
            contacts.append([code, SITE, "联系人 %03d" % serial,
                             "yes" if serial <= 300 else "no", "active", ""])
    for offset in range(12):
        serial += 1
        contacts.append([ACTIVE[offset], SITE, "联系人 %03d" % serial, "yes", "invalid", ""])
    for offset in range(8):
        serial += 1
        contacts.append([ACTIVE[offset + 40], SITE, "联系人 %03d" % serial, "yes", "active",
                         "2026-10-09 09:30:00"])
    contacts.append(["C-0901", SITE_SECOND, "联系人 901", "yes", "active", ""])
    contacts.append(["C-0902", SITE_SECOND, "联系人 902", "no", "active", ""])
    write("contact.csv", ["company_code", "site_id", "display_name", "verified", "status", "deleted_at"], contacts)

    daily: list[list[str]] = []
    for index, code in enumerate(BOTH + MINI_ONLY):
        for position, day in enumerate(days):
            if age(day) > 29:
                continue
            if (position + index) % 3 != 0:
                continue
            active = (position * 7 + index * 3) % 4 + 1
            daily.append([SITE, code, day.isoformat(), str(active),
                          str(((position * 5 + index * 11) % 12) + active)])
    for index, code in enumerate(MINI_OLD):
        for position, day in enumerate(days):
            if not 40 <= age(day) <= 80:
                continue
            if (position + index) % 4 != 0:
                continue
            active = (position * 3 + index) % 3 + 1
            daily.append([SITE, code, day.isoformat(), str(active), str(active * 4)])
    write("trk_daily.csv", ["site_id", "company_code", "stat_date", "active_contacts", "mini_events"], daily)

    interactions: list[list[str]] = []
    for index, code in enumerate(BOTH + OFFLINE_ONLY):
        for position, day in enumerate(days):
            if age(day) > 29:
                continue
            if (position + index * 5) % 9 != 0:
                continue
            kind = ("visit", "call", "meeting")[(position + index) % 3]
            interactions.append([SITE, code, kind, day.isoformat(), ""])
    for index, code in enumerate(OFFLINE_OLD):
        for position, day in enumerate(days):
            if not 45 <= age(day) <= 85:
                continue
            if (position + index * 3) % 11 != 0:
                continue
            interactions.append([SITE, code, "visit", day.isoformat(), ""])
    # A note is not valid contact; a soft-deleted visit and a visit dated after the
    # anchor must be ignored as well. All three rows belong to two young
    # offline-only companies whose valid visits keep them inside the numerator.
    for offset in range(0, 27, 6):
        interactions.append([SITE, OFFLINE_ONLY[0], "note", (ANCHOR - timedelta(days=offset)).isoformat(), ""])
    interactions.append([SITE, OFFLINE_ONLY[1], "visit", (ANCHOR - timedelta(days=9)).isoformat(),
                         "2026-10-05 12:00:00"])
    interactions.append([SITE, OFFLINE_ONLY[2], "visit", (ANCHOR + timedelta(days=1)).isoformat(), ""])
    write("crm_interaction.csv", ["site_id", "company_code", "interaction_type", "occurred_on", "deleted_at"],
          interactions)

    pages: list[list[str]] = []
    for route_index, route in enumerate(ROUTES):
        for position, day in enumerate(days):
            pv = (route_index + 3) * (len(ROUTES) - route_index) * 2 + (position % 7) * 3
            if route in TIE_ROUTES:
                pv = 400 + (position % 7) * 3
            pages.append([SITE, route, day.isoformat(), str(pv), str(max(1, pv // 4 + 1))])
    write("trk_page.csv", ["site_id", "route", "stat_date", "pv", "uv"], pages)

    hall: list[list[str]] = []
    for position, day in enumerate(days):
        hall.append([SITE, day.isoformat(), str(120 + (position % 40)), str(9 + (position % 7))])
    write("trk_hall.csv", ["site_id", "stat_date", "exposure", "conversion"], hall)

    events: list[list[str]] = []
    for event_index, title in enumerate(["产业资源对接会", "会员开放日", "供应链沙龙"]):
        held = ANCHOR - timedelta(days=6 + event_index * 3)
        for seat in range(8 + event_index):
            events.append([SITE, title, held.isoformat(), "报名人 %02d" % (seat + 1),
                           "yes" if (seat + event_index) % 3 != 2 else "no"])
    write("event_registration.csv", ["site_id", "event_title", "held_on", "person", "attended"], events)

    raw: list[list[str]] = []
    for day in days[-30:]:
        for slot in range(3):
            raw.append([SITE, ACTIVE[slot], "/pages/home/index", "view",
                        "%sT%02d:15:00" % (day.isoformat(), 9 + slot)])
    write("trk_event_raw.csv", ["site_id", "company_code", "route", "event_name", "occurred_at"], raw)


if __name__ == "__main__":
    main()
