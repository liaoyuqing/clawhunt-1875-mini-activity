"""MC-003 to MC-006: gap-free trend, funnel ratios and the deterministic top ten."""
from __future__ import annotations

from datetime import date, timedelta


def _trend(reader, period="30d", site="S-1001"):
    payload = reader.get("/api/dash/mini-activity", params={"site_id": site, "period": period}).json()
    return payload["data"]["trend"]


def test_trend_has_one_point_per_day_without_gaps(reader):
    points = _trend(reader)
    assert len(points) == 30
    days = [date.fromisoformat(point["date"]) for point in points]
    assert days[0] == date(2026, 10, 30)
    assert days[-1] == date(2026, 11, 28)
    for earlier, later in zip(days, days[1:]):
        assert later - earlier == timedelta(days=1)


def test_trend_fills_zero_on_days_without_activity(reader):
    points = _trend(reader, "90d")
    zero_days = [point for point in points if point["dau"] == 0]
    assert len(points) == 90
    assert zero_days, "the 90-day window must contain quiet days, otherwise the fill is untested"
    assert all(point["date"] for point in zero_days)


def test_trend_dau_matches_the_daily_summary(reader, expected):
    points = {point["date"]: point["dau"] for point in _trend(reader)}
    oracle = expected["ac1"]["trend"]
    assert len(oracle) == 30
    for point in oracle:
        assert points[point["date"]] == point["dau"], point["date"]


def test_trend_mau_is_monotonic_free_and_bounded(reader):
    points = _trend(reader, "90d")
    assert all(0 <= point["mau"] <= 120 for point in points)
    assert max(point["mau"] for point in points) > 0


def test_hall_conversion_matches_the_oracle(reader, expected):
    data = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"}).json()["data"]
    block = data["hall_conversion"]
    oracle = expected["ac1"]["hall_conversion"]
    assert block["code"] == "MC-004"
    assert block["numerator"] == oracle["numerator"]
    assert block["denominator"] == oracle["denominator"]
    assert block["value"] == oracle["value"]


def test_event_attendance_matches_the_oracle(reader, expected):
    data = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"}).json()["data"]
    block = data["event_attendance"]
    oracle = expected["ac1"]["event_attendance"]
    assert block["code"] == "MC-005"
    assert block["numerator"] == oracle["numerator"]
    assert block["denominator"] == oracle["denominator"]
    assert block["value"] == oracle["value"]
    assert block["attended"] == oracle["numerator"]
    assert block["registered"] == oracle["denominator"]


def test_zero_denominators_are_reported_not_raised(reader):
    """Site S-1004 has no traffic at all, so every ratio must degrade to null."""
    data = reader.get("/api/dash/mini-activity", params={"site_id": "S-1004", "period": "30d"}).json()["data"]
    assert data["hall_conversion"]["value"] is None
    assert data["event_attendance"]["value"] is None
    assert data["monthly_active"]["value"] == 0.0
    assert data["top_pages"] == []


def test_top_pages_returns_ten_rows_ordered_by_page_view(reader, expected):
    block = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"}).json()["data"]["top_pages"]
    oracle = expected["ac1"]["top_pages"]
    assert len(block) == len(oracle) == 10
    assert [row["route"] for row in block] == [row["route"] for row in oracle]
    views = [row["pv"] for row in block]
    assert views == sorted(views, reverse=True)
    assert [row["rank"] for row in block] == list(range(1, 11))


def test_top_pages_breaks_ties_by_route_name(reader):
    """The two tied routes must come out in ascending route order, run after run."""
    block = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"}).json()["data"]["top_pages"]
    tied = [row for row in block if row["pv"] == block[0]["pv"]]
    assert len(tied) == 2
    assert tied[0]["route"] == "/pages/jobs/index"
    assert tied[1]["route"] == "/pages/notice/index"
    again = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"}).json()["data"]["top_pages"]
    assert [row["route"] for row in again] == [row["route"] for row in block]


def test_top_pages_carries_both_metrics(reader):
    block = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"}).json()["data"]["top_pages"]
    for row in block:
        assert row["pv"] > 0
        assert 0 < row["uv"] <= row["pv"]
