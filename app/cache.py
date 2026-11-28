"""Payload cache keyed by site, period and the metric-library version.

The version segment is what makes a metric change visible: bumping the registry
version produces a different key, so an old payload can never be served after a
calculation changed.
"""
from __future__ import annotations

import json
from typing import Any


class PayloadCache:
    def __init__(self, client: Any, ttl: int = 300) -> None:
        self._client = client
        self._ttl = ttl

    @staticmethod
    def key(site_id: str, period: str, version: str) -> str:
        return "dash:mini-activity:%s:%s:%s" % (site_id, period, version)

    def get(self, site_id: str, period: str, version: str) -> dict | None:
        raw = self._client.get(self.key(site_id, period, version))
        if raw is None:
            return None
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        return json.loads(raw)

    def put(self, site_id: str, period: str, version: str, payload: dict) -> None:
        self._client.setex(
            self.key(site_id, period, version),
            self._ttl,
            json.dumps(payload, ensure_ascii=False, sort_keys=True),
        )

    def clear(self) -> None:
        self._client.flushdb()


class NullCache:
    """Used when no cache endpoint is configured: every call misses, nothing breaks."""

    def get(self, site_id: str, period: str, version: str) -> dict | None:
        return None

    def put(self, site_id: str, period: str, version: str, payload: dict) -> None:
        return None

    def clear(self) -> None:
        return None


def make_cache(redis_url: str, ttl: int) -> PayloadCache | NullCache:
    if not redis_url:
        return NullCache()
    try:
        import fakeredis

        return PayloadCache(fakeredis.FakeRedis.from_url(redis_url), ttl=ttl)
    except Exception:
        return NullCache()
