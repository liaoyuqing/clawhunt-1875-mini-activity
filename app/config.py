"""Runtime settings, read from the environment only.

No credential is ever stored in code or in the repository: the caller table of
the panel API is read from DASH_TOKENS, the database URL from DASH_DATABASE_URL
and the cache endpoint from DASH_REDIS_URL.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

DEFAULT_SITES = ("S-1001", "S-1003")


@dataclass(frozen=True)
class Principal:
    """The caller resolved from an API token."""

    agent: str
    scopes: frozenset[str]
    sites: frozenset[str]

    def can_read_site(self, site_id: str) -> bool:
        return site_id in self.sites


@dataclass(frozen=True)
class Settings:
    database_url: str
    redis_url: str
    cache_ttl: int
    principals: dict[str, Principal] = field(default_factory=dict)

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.environ.get("DASH_DATABASE_URL", "sqlite+pysqlite:///:memory:"),
            redis_url=os.environ.get("DASH_REDIS_URL", ""),
            cache_ttl=int(os.environ.get("DASH_CACHE_TTL", "300")),
            principals=parse_principals(os.environ.get("DASH_TOKENS", "")),
        )


def parse_principals(raw: str) -> dict[str, Principal]:
    """Parse the DASH_TOKENS JSON document: token -> {agent, scopes, sites}."""
    if not raw.strip():
        return {}
    document = json.loads(raw)
    parsed: dict[str, Principal] = {}
    for token, entry in document.items():
        parsed[token] = Principal(
            agent=entry["agent"],
            scopes=frozenset(entry.get("scopes", [])),
            sites=frozenset(entry.get("sites", DEFAULT_SITES)),
        )
    return parsed
