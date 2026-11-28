"""The response envelope is the same shape for success and for every error."""
from __future__ import annotations

KEYS = {"code", "message", "data", "request_id"}


def test_success_envelope_shape(reader):
    payload = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"}).json()
    assert set(payload) == KEYS
    assert payload["code"] == 0
    assert payload["message"] == "ok"
    assert payload["data"] is not None
    assert len(payload["request_id"]) == 32


def test_success_envelope_carries_the_six_blocks(reader):
    data = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"}).json()["data"]
    for block in ("cert_coverage", "monthly_active", "trend", "hall_conversion", "event_attendance", "top_pages"):
        assert block in data, block
    assert [data["cert_coverage"]["code"], data["monthly_active"]["code"]] == ["MC-001", "MC-002"]


def test_error_envelope_has_a_non_zero_code_and_null_data(client):
    response = client.get("/api/dash/mini-activity", params={"site_id": "S-1001"})
    payload = response.json()
    assert response.status_code == 401
    assert set(payload) == KEYS
    assert payload["code"] != 0
    assert payload["data"] is None


def test_request_id_is_echoed_back(reader):
    response = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001"},
                          headers={"X-Request-Id": "probe-0001"})
    assert response.json()["request_id"] == "probe-0001"
    assert response.headers["X-Request-Id"] == "probe-0001"


def test_meta_block_documents_the_window_and_sources(reader):
    data = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"}).json()["data"]
    meta = data["meta"]
    assert meta["site_id"] == "S-1001"
    assert meta["period"] == "30d"
    assert meta["window"] == {"start": "2026-10-30", "end": "2026-11-28", "days": 30}
    assert "trk_daily_summary" in meta["sources"]
    assert "s2_crm_interaction" in meta["sources"]
    assert all("event_raw" not in name for name in meta["sources"])


def test_health_endpoint_answers(reader):
    assert reader.get("/healthz").json()["data"] == {"status": "up"}
