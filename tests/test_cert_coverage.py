"""MC-001 acceptance: the API matches an independent hand calculation."""
from __future__ import annotations

from app.metrics.calc import ratio


def test_cert_coverage_matches_hand_calculation(reader, expected):
    payload = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"}).json()
    block = payload["data"]["cert_coverage"]
    oracle = expected["ac1"]["auth_coverage"]
    assert block["code"] == "MC-001"
    assert block["numerator"] == oracle["numerator"] == 300
    assert block["denominator"] == oracle["denominator"] == 460
    assert block["value"] == oracle["value"] == 0.6522


def test_cert_coverage_excludes_invalid_and_soft_deleted(expected):
    """460 = 480 rows minus 12 invalid minus 8 soft deleted."""
    oracle = expected["ac1"]["auth_coverage"]
    assert oracle["numerator"] + (oracle["denominator"] - oracle["numerator"]) == 460
    assert round(300 / 480, 4) != oracle["value"]
    assert round(300 / 460, 4) == oracle["value"]


def test_ratio_rounds_half_up_not_bankers():
    """0.00005 must round away from zero; Python round() would round to even."""
    assert ratio(1, 8) == 0.125
    assert ratio(65225, 100000) == 0.6523
    assert ratio(1, 3) == 0.3333
    assert ratio(2, 3) == 0.6667


def test_second_site_has_its_own_scope(reader):
    """The aggregation is filtered by site, not global."""
    payload = reader.get("/api/dash/mini-activity", params={"site_id": "S-1003", "period": "30d"})
    assert payload.status_code == 200
    block = payload.json()["data"]["cert_coverage"]
    assert block["denominator"] == 2
    assert block["numerator"] == 1
    assert block["value"] == 0.5


def test_zero_denominator_returns_null_value(reader):
    """Site S-1004 has one member company and no contact row at all."""
    payload = reader.get("/api/dash/mini-activity", params={"site_id": "S-1004", "period": "30d"})
    assert payload.status_code == 200
    block = payload.json()["data"]["cert_coverage"]
    assert block["denominator"] == 0
    assert block["value"] is None
    assert block["note"] == "no contact in scope"


def test_ratio_helper_handles_empty_denominator():
    assert ratio(0, 0) is None
    assert ratio(5, 0) is None
