"""Period validation: an unknown token is a 422, never a silent default."""
from __future__ import annotations

import pytest

from app.errors import InvalidPeriod
from app.metrics.period import resolve


@pytest.mark.parametrize("period", ["7d", "30d", "90d"])
def test_known_periods_are_accepted(reader, period):
    response = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": period})
    assert response.status_code == 200
    assert response.json()["data"]["meta"]["period"] == period


@pytest.mark.parametrize("period", ["1d", "365d", "month", "30", "30D"])
def test_unknown_period_is_rejected(reader, period):
    response = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": period})
    assert response.status_code == 422
    assert response.json()["code"] == 42201
    assert response.json()["data"] is None


def test_default_period_is_thirty_days(reader):
    response = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001"})
    assert response.json()["data"]["meta"]["period"] == "30d"
    assert response.json()["data"]["meta"]["window"]["days"] == 30


def test_resolve_rejects_unknown_token_directly():
    with pytest.raises(InvalidPeriod):
        resolve("2d", __import__("datetime").date(2026, 11, 28))
