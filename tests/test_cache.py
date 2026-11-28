"""Payload caching: a hit must not touch the database, a version bump must miss."""
from __future__ import annotations

from datetime import date

from app.cache import NullCache, PayloadCache
from app.cache_memory import MemoryCacheClient
from app.metrics.period import resolve
from app.sqlwatch import SqlRecorder


def test_second_request_is_served_from_cache(reader, app):
    first = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"}).json()
    recorder = SqlRecorder().attach(app.state.engine)
    try:
        second = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"}).json()
    finally:
        recorder.detach(app.state.engine)
    assert first["data"]["meta"]["cache_hit"] is False
    assert second["data"]["meta"]["cache_hit"] is True
    assert recorder.statements == []
    assert first["data"]["cert_coverage"] == second["data"]["cert_coverage"]


def test_cache_key_carries_site_period_and_version():
    key = PayloadCache.key("S-1001", "30d", "2026.11.1")
    assert key == "dash:mini-activity:S-1001:30d:2026.11.1"
    assert PayloadCache.key("S-1001", "7d", "2026.11.1") != key
    assert PayloadCache.key("S-1003", "30d", "2026.11.1") != key
    assert PayloadCache.key("S-1001", "30d", "2026.12.0") != key


def test_version_bump_invalidates_the_previous_entry(reader, app):
    reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"})
    assert app.state.cache.get("S-1001", "30d", "2026.11.1") is not None
    assert app.state.cache.get("S-1001", "30d", "2026.12.0") is None


def test_metric_version_is_reported_in_meta(reader):
    payload = reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"}).json()
    assert payload["data"]["meta"]["metric_version"] == "2026.11.1"


def test_cache_entries_are_keyed_per_site(reader, app):
    reader.get("/api/dash/mini-activity", params={"site_id": "S-1001", "period": "30d"})
    reader.get("/api/dash/mini-activity", params={"site_id": "S-1003", "period": "30d"})
    assert len(app.state.cache._client.keys("dash:mini-activity:*")) == 2


def test_null_cache_is_a_safe_noop():
    assert NullCache().get("S-1001", "30d", "v") is None
    NullCache().put("S-1001", "30d", "v", {"a": 1})
    assert NullCache().clear() is None


def test_memory_cache_honours_ttl_and_flush():
    client = MemoryCacheClient()
    client.setex("k", 60, "v")
    assert client.get("k") == "v"
    assert client.dbsize() == 1
    client.setex("short", 0, "v")
    assert client.get("short") is None
    client.flushdb()
    assert client.dbsize() == 0


def test_period_window_is_inclusive():
    window = resolve("30d", date(2026, 11, 28))
    assert window.start == date(2026, 10, 30)
    assert window.end == date(2026, 11, 28)
    assert window.days == 30
