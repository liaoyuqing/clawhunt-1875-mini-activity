"""Runtime settings, read from the environment only.

No credential is ever stored in code or in the repository. The caller table of
the panel API comes from DASH_TOKENS (a JSON document) or from the file named by
DASH_TOKENS_FILE; the database URL comes from DASH_DATABASE_URL and the cache
endpoint from DASH_REDIS_URL.

The token document is treated as untrusted input: it is parsed once at start-up
under a strict schema, bounded in size and in entry count, and only a SHA-256
digest of each token is kept in memory. A malformed document stops the process
with a message that names the offending field but never quotes the value, so a
bad environment cannot turn into a per-request failure.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

DEFAULT_SITES = ("S-1001", "S-1003")

MAX_DOCUMENT_BYTES = 64 * 1024
MAX_PRINCIPALS = 512
MIN_TOKEN_LENGTH = 16
MAX_TOKEN_LENGTH = 128

TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9._~+/=-]{%d,%d}$" % (MIN_TOKEN_LENGTH, MAX_TOKEN_LENGTH))
SITE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$")
SCOPE_PATTERN = re.compile(r"^[a-z][a-z0-9:_-]{0,63}$")
AGENT_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._@-]{0,63}$")

PRINCIPAL_KEYS = frozenset({"agent", "scopes", "sites"})


class SettingsError(RuntimeError):
    """Raised at start-up when the environment cannot be turned into settings."""


def digest(token: str) -> str:
    """The only form in which a caller token is kept in memory."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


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
    principals: Mapping[str, Principal] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Normalise the caller table so that no plaintext token is ever retained.

        Callers may pass the table keyed by the token itself (which is what the
        tests and the reporting tools do); the value stored on the instance is
        always keyed by the digest of that token.
        """
        normalised: dict[str, Principal] = {}
        for key, principal in dict(self.principals).items():
            normalised[digest(key) if not _is_digest(key) else key] = principal
        object.__setattr__(self, "principals", normalised)

    def resolve(self, token: str) -> Principal | None:
        """Look a presenter token up by digest; no plaintext comparison is kept."""
        if not TOKEN_PATTERN.match(token or ""):
            return None
        return self.principals.get(digest(token))

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "Settings":
        env = os.environ if environ is None else environ
        return cls(
            database_url=env.get("DASH_DATABASE_URL", "sqlite+pysqlite:///:memory:"),
            redis_url=env.get("DASH_REDIS_URL", ""),
            cache_ttl=_cache_ttl(env.get("DASH_CACHE_TTL", "300")),
            principals=parse_principals(read_token_document(env)),
        )


def _is_digest(value: str) -> bool:
    return len(value) == 64 and all(character in "0123456789abcdef" for character in value)


def _cache_ttl(raw: str) -> int:
    try:
        ttl = int(raw)
    except (TypeError, ValueError):
        raise SettingsError("DASH_CACHE_TTL must be an integer") from None
    if not 0 <= ttl <= 86400:
        raise SettingsError("DASH_CACHE_TTL must be between 0 and 86400 seconds")
    return ttl


def read_token_document(environ: Mapping[str, str] | None = None) -> str:
    """The token document itself, from the environment or from the named file."""
    env = os.environ if environ is None else environ
    inline = env.get("DASH_TOKENS", "")
    path = env.get("DASH_TOKENS_FILE", "")
    if path:
        try:
            text = Path(path).read_text(encoding="utf-8")
        except OSError as exc:
            raise SettingsError("DASH_TOKENS_FILE could not be read: %s" % exc.errno) from None
        if inline.strip():
            raise SettingsError("set either DASH_TOKENS or DASH_TOKENS_FILE, not both")
        return text
    return inline


def parse_principals(raw: str) -> dict[str, Principal]:
    """Parse and validate the token document: token -> {agent, scopes, sites}.

    Everything that can go wrong here is a start-up error, never a request error:
    a partially understood document would otherwise grant or deny access by
    accident. Messages name the field, never the value.
    """
    if not raw.strip():
        return {}
    if len(raw.encode("utf-8")) > MAX_DOCUMENT_BYTES:
        raise SettingsError("token document is larger than %d bytes" % MAX_DOCUMENT_BYTES)
    try:
        document = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SettingsError("token document is not valid JSON (line %d column %d)" % (exc.lineno, exc.colno)) from None
    if not isinstance(document, dict):
        raise SettingsError("token document must be a JSON object")
    if len(document) > MAX_PRINCIPALS:
        raise SettingsError("token document has more than %d entries" % MAX_PRINCIPALS)

    parsed: dict[str, Principal] = {}
    for index, (token, entry) in enumerate(document.items()):
        if not TOKEN_PATTERN.match(token or ""):
            raise SettingsError(
                "token document entry %d: key must be %d to %d URL-safe characters"
                % (index, MIN_TOKEN_LENGTH, MAX_TOKEN_LENGTH)
            )
        parsed[token] = _principal(entry, index)
    return parsed


def _principal(entry: Any, index: int) -> Principal:
    if not isinstance(entry, dict):
        raise SettingsError("token document entry %d: value must be a JSON object" % index)
    unknown = set(entry) - PRINCIPAL_KEYS
    if unknown:
        raise SettingsError(
            "token document entry %d: unknown field %s" % (index, ", ".join(sorted(unknown)))
        )
    agent = entry.get("agent")
    if not isinstance(agent, str) or not AGENT_PATTERN.match(agent):
        raise SettingsError("token document entry %d: agent must be a short identifier" % index)
    scopes = _string_list(entry.get("scopes", []), "scopes", index, SCOPE_PATTERN)
    sites = _string_list(entry.get("sites", list(DEFAULT_SITES)), "sites", index, SITE_PATTERN)
    return Principal(agent=agent, scopes=frozenset(scopes), sites=frozenset(sites))


def _string_list(value: Any, field_name: str, index: int, pattern: re.Pattern[str]) -> list[str]:
    if not isinstance(value, list):
        raise SettingsError("token document entry %d: %s must be a JSON array" % (index, field_name))
    if len(value) > 64:
        raise SettingsError("token document entry %d: %s has more than 64 entries" % (index, field_name))
    for item in value:
        if not isinstance(item, str) or not pattern.match(item):
            raise SettingsError("token document entry %d: invalid %s value" % (index, field_name))
    return list(value)
