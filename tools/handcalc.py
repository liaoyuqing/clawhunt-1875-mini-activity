"""Independent hand calculation over the fictional data set.

This script deliberately imports nothing from the application: it opens the CSVs
and walks them with plain loops. Its output is committed as the answer sheet that
the test suite compares the API against, so the comparison proves the aggregator
and an independent reader of the same data agree.

Run:  python tools/handcalc.py
Writes: tests/fixtures/mini_activity/expected/ac1.json, ac2.json, ac3.json
"""
from __future__ import annotations

import csv
import json
import os
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FIXTURES = os.path.join(ROOT, "tests", "fixtures", "mini_activity")
EXPECTED = os.path.join(FIXTURES, "expected")

ANCHOR = date(2026, 11, 28)
VALID_TYPES = ("visit", "call", "meeting")
PERIOD_DAYS = {"7d": 7, "30d": 30, "90d": 90}


def load(name: str) -> list[dict[str, str]]:
    with open(os.path.join(FIXTURES, name), encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def window(period: str, anchor: date = ANCHOR) -> tuple[date, date]:
    span = PERIOD_DAYS[period]
    return anchor - timedelta(days=span - 1), anchor


def four_places(numerator: int, denominator: int):
    if denominator == 0:
        return None
    raw = Decimal(numerator) / Decimal(denominator)
    return float(raw.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


def active_company_codes(site_id: str) -> set[str]:
    codes = set()
    for row in load("member_company.csv"):
        if row["site_id"] != site_id:
            continue
        if row["deleted_at"] or row["status"] != "active":
            continue
        codes.add(row["company_code"])
    return codes


def contact_coverage(site_id: str) -> dict:
    codes = active_company_codes(site_id)
    total = 0
    verified = 0
    for row in load("contact.csv"):
        if row["site_id"] != site_id or row["company_code"] not in codes:
            continue
        if row["deleted_at"] or row["status"] != "active":
            continue
        total += 1
        if row["verified"] == "yes":
            verified += 1
    return {"numerator": verified, "denominator": total, "value": four_places(verified, total)}


def activity_split(period: str, site_id: str) -> dict:
    start, end = window(period)
    codes = active_company_codes(site_id)
    mini: set[str] = set()
    mini_events: dict[str, int] = {}
    for row in load("trk_daily.csv"):
        if row["site_id"] != site_id or row["company_code"] not in codes:
            continue
        day = date.fromisoformat(row["stat_date"])
        if not (start <= day <= end):
            continue
        mini.add(row["company_code"])
        mini_events[row["company_code"]] = mini_events.get(row["company_code"], 0) + int(row["mini_events"])
    offline: set[str] = set()
    offline_counts: dict[str, int] = {}
    for row in load("crm_interaction.csv"):
        if row["site_id"] != site_id or row["company_code"] not in codes:
            continue
        if row["deleted_at"] or row["interaction_type"] not in VALID_TYPES:
            continue
        day = date.fromisoformat(row["occurred_on"])
        if not (start <= day <= end):
            continue
        offline.add(row["company_code"])
        offline_counts[row["company_code"]] = offline_counts.get(row["company_code"], 0) + 1
    return {
        "mini": mini,
        "offline": offline,
        "mini_events": mini_events,
        "offline_counts": offline_counts,
        "companies": codes,
    }


def monthly_active(period: str, site_id: str) -> dict:
    split = activity_split(period, site_id)
    active = split["mini"] | split["offline"]
    total = len(split["companies"])
    return {
        "numerator": len(active),
        "denominator": total,
        "value": four_places(len(active), total),
        "members": sorted(active),
    }


def trend(period: str, site_id: str) -> list[dict]:
    start, end = window(period)
    per_day_contacts: dict[str, int] = {}
    per_day_companies: dict[str, set[str]] = {}
    for row in load("trk_daily.csv"):
        if row["site_id"] != site_id:
            continue
        day = row["stat_date"]
        if not (start.isoformat() <= day <= end.isoformat()):
            continue
        per_day_contacts[day] = per_day_contacts.get(day, 0) + int(row["active_contacts"])
        if int(row["active_contacts"]) > 0:
            per_day_companies.setdefault(day, set()).add(row["company_code"])
    for row in load("crm_interaction.csv"):
        if row["site_id"] != site_id or row["deleted_at"]:
            continue
        if row["interaction_type"] not in VALID_TYPES:
            continue
        day = row["occurred_on"]
        if not (start.isoformat() <= day <= end.isoformat()):
            continue
        per_day_companies.setdefault(day, set()).add(row["company_code"])

    points = []
    cursor = start
    while cursor <= end:
        rolling: set[str] = set()
        for offset in range(30):
            rolling |= per_day_companies.get((cursor - timedelta(days=offset)).isoformat(), set())
        points.append({"date": cursor.isoformat(), "dau": per_day_contacts.get(cursor.isoformat(), 0),
                       "mau": len(rolling)})
        cursor += timedelta(days=1)
    return points


def hall(period: str, site_id: str) -> dict:
    start, end = window(period)
    exposure = conversion = 0
    for row in load("trk_hall.csv"):
        if row["site_id"] != site_id:
            continue
        day = date.fromisoformat(row["stat_date"])
        if start <= day <= end:
            exposure += int(row["exposure"])
            conversion += int(row["conversion"])
    return {"numerator": conversion, "denominator": exposure, "value": four_places(conversion, exposure)}


def attendance(period: str, site_id: str) -> dict:
    start, end = window(period)
    registered = attended = 0
    for row in load("event_registration.csv"):
        if row["site_id"] != site_id:
            continue
        day = date.fromisoformat(row["held_on"])
        if start <= day <= end:
            registered += 1
            attended += 1 if row["attended"] == "yes" else 0
    return {"numerator": attended, "denominator": registered, "value": four_places(attended, registered)}


def top_pages(period: str, site_id: str, limit: int = 10) -> list[dict]:
    start, end = window(period)
    pv: dict[str, int] = {}
    uv: dict[str, int] = {}
    for row in load("trk_page.csv"):
        if row["site_id"] != site_id:
            continue
        day = date.fromisoformat(row["stat_date"])
        if not (start <= day <= end):
            continue
        pv[row["route"]] = pv.get(row["route"], 0) + int(row["pv"])
        uv[row["route"]] = uv.get(row["route"], 0) + int(row["uv"])
    ordered = sorted(pv.items(), key=lambda item: (-item[1], item[0]))
    return [{"route": route, "pv": value, "uv": uv[route]} for route, value in ordered[:limit]]


def main() -> None:
    os.makedirs(EXPECTED, exist_ok=True)
    site = "S-1001"
    coverage = contact_coverage(site)
    mau = monthly_active("30d", site)
    au = {
        "site_id": site,
        "period": "30d",
        "anchor": ANCHOR.isoformat(),
        "auth_coverage": coverage,
        "monthly_active": mau,
        "hall_conversion": hall("30d", site),
        "event_attendance": attendance("30d", site),
        "top_pages": top_pages("30d", site),
        "trend": trend("30d", site),
    }
    path = os.path.join(EXPECTED, "ac1.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(au, handle, ensure_ascii=False, indent=2, sort_keys=True)
    print("ac1.json auth_coverage=%s(%d/%d) mau_ratio=%s(%d/%d)"
          % (coverage["value"], coverage["numerator"], coverage["denominator"],
             mau["value"], mau["numerator"], mau["denominator"]))

    split = activity_split("30d", site)
    lines = []
    for code in sorted(split["companies"]):
        mini_events = split["mini_events"].get(code, 0)
        offline = split["offline_counts"].get(code, 0)
        counted = "yes" if (code in split["mini"] or code in split["offline"]) else "no"
        lines.append("company=%s mini_events=%d crm_offline=%d counted=%s"
                     % (code, mini_events, offline, counted))
    for period in ("7d", "30d", "90d"):
        part = monthly_active(period, site)
        lines.append("period=%s active=%d total=%d value=%s"
                     % (period, part["numerator"], part["denominator"], part["value"]))
    lines.append("union_size=%d mini_only=%d offline_only=%d both=%d"
                 % (len(split["mini"] | split["offline"]),
                    len(split["mini"] - split["offline"]),
                    len(split["offline"] - split["mini"]),
                    len(split["mini"] & split["offline"])))
    with open(os.path.join(EXPECTED, "ac2.json"), "w", encoding="utf-8") as handle:
        json.dump({"lines": lines, "offline_only": sorted(split["offline"] - split["mini"]),
                   "mini_only": sorted(split["mini"] - split["offline"]),
                   "both": sorted(split["mini"] & split["offline"])},
                  handle, ensure_ascii=False, indent=2)
    print("\n".join(lines))

    pages = top_pages("30d", site)
    with open(os.path.join(EXPECTED, "ac3.json"), "w", encoding="utf-8") as handle:
        json.dump({"top_pages": pages}, handle, ensure_ascii=False, indent=2)
    print("top_pages=%d first=%s" % (len(pages), pages[0]["route"] if pages else "-"))


if __name__ == "__main__":
    main()
