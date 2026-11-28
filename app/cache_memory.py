"""A tiny in-process Redis stand-in used by the tests when no server is available.

It implements exactly the four commands the panel cache uses: get, setex, flushdb
and an entry count. TTL is honoured on read.
"""
from __future__ import annotations

import time


class MemoryCacheClient:
    def __init__(self) -> None:
        self._data: dict[str, tuple[str, float]] = {}

    def get(self, key: str) -> str | None:
        entry = self._data.get(key)
        if entry is None:
            return None
        value, expires = entry
        if expires and expires < time.time():
            self._data.pop(key, None)
            return None
        return value

    def setex(self, key: str, ttl: int, value: str) -> bool:
        self._data[key] = (value, time.time() + ttl if ttl > 0 else time.time() - 1)
        return True

    def flushdb(self) -> bool:
        self._data.clear()
        return True

    def dbsize(self) -> int:
        return len(self._data)

    def keys(self, pattern: str = "*") -> list[str]:
        prefix = pattern.rstrip("*")
        return [key for key in self._data if key.startswith(prefix)]
