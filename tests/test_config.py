"""Caller table: the token document is validated once at start-up, never per request."""
from __future__ import annotations

import hashlib
import json

import pytest

from app.config import Settings, SettingsError, digest, parse_principals

VALID = {
    "token-reader-0001": {"agent": "panel-reader", "scopes": ["dash:read"], "sites": ["S-1001"]},
}


def document(**overrides) -> str:
    return json.dumps(overrides or VALID)


def test_a_well_formed_document_is_accepted():
    parsed = parse_principals(document())
    principal = parsed["token-reader-0001"]
    assert principal.agent == "panel-reader"
    assert principal.scopes == frozenset({"dash:read"})
    assert principal.sites == frozenset({"S-1001"})


def test_an_empty_document_yields_no_caller():
    assert parse_principals("") == {}
    assert parse_principals("   ") == {}


def test_malformed_json_is_a_startup_error_not_a_request_error():
    with pytest.raises(SettingsError) as excinfo:
        parse_principals("{not json")
    assert "not valid JSON" in str(excinfo.value)


def test_a_document_that_is_not_an_object_is_rejected():
    with pytest.raises(SettingsError):
        parse_principals("[1, 2, 3]")


def test_a_short_token_key_is_rejected():
    with pytest.raises(SettingsError) as excinfo:
        parse_principals(json.dumps({"short": {"agent": "a", "scopes": [], "sites": []}}))
    assert "URL-safe characters" in str(excinfo.value)


def test_a_token_key_with_separators_is_rejected():
    hostile = "ok-token-0001; DROP TABLE principals"
    with pytest.raises(SettingsError):
        parse_principals(json.dumps({hostile: {"agent": "a", "scopes": [], "sites": []}}))


def test_an_unknown_field_is_rejected():
    with pytest.raises(SettingsError) as excinfo:
        parse_principals(json.dumps({"token-reader-0001": {
            "agent": "panel-reader", "scopes": ["dash:read"], "sites": ["S-1001"],
            "role": "admin",
        }}))
    assert "unknown field role" in str(excinfo.value)


def test_a_bad_scope_or_site_value_is_rejected():
    with pytest.raises(SettingsError):
        parse_principals(json.dumps({"token-reader-0001": {
            "agent": "panel-reader", "scopes": ["dash:read", "DROP"], "sites": ["S-1001"]}}))
    with pytest.raises(SettingsError):
        parse_principals(json.dumps({"token-reader-0001": {
            "agent": "panel-reader", "scopes": ["dash:read"], "sites": ["S-1001 OR 1=1"]}}))


def test_a_document_of_the_wrong_type_for_a_field_is_rejected():
    with pytest.raises(SettingsError):
        parse_principals(json.dumps({"token-reader-0001": {
            "agent": "panel-reader", "scopes": "dash:read", "sites": ["S-1001"]}}))


def test_an_oversized_document_is_rejected_before_parsing():
    padding = {"token-reader-0001": {"agent": "panel-reader", "scopes": ["dash:read"],
                                     "sites": ["S-1001"], "pad": "x" * 70000}}
    with pytest.raises(SettingsError):
        parse_principals(json.dumps(padding))


def test_a_plaintext_token_is_never_retained_on_the_settings_object():
    settings = Settings(database_url="sqlite+pysqlite:///:memory:", redis_url="",
                        cache_ttl=300, principals=parse_principals(document()))
    assert "token-reader-0001" not in settings.principals
    assert settings.principals[digest("token-reader-0001")].agent == "panel-reader"
    assert settings.resolve("token-reader-0001") is not None


def test_an_unknown_or_misshapen_token_resolves_to_nothing():
    settings = Settings(database_url="sqlite+pysqlite:///:memory:", redis_url="",
                        cache_ttl=300, principals=parse_principals(document()))
    assert settings.resolve("token-not-in-table") is None
    assert settings.resolve("") is None
    assert settings.resolve("x" * 400) is None
    assert settings.resolve("token-reader-0001\n") is None


def test_a_bad_cache_ttl_stops_the_process():
    with pytest.raises(SettingsError):
        Settings.from_env({"DASH_CACHE_TTL": "not-a-number"})
    with pytest.raises(SettingsError):
        Settings.from_env({"DASH_CACHE_TTL": "-5"})


def test_the_two_token_sources_are_mutually_exclusive(tmp_path):
    path = tmp_path / "tokens.json"
    path.write_text(document(), encoding="utf-8")
    with pytest.raises(SettingsError):
        Settings.from_env({"DASH_TOKENS": document(), "DASH_TOKENS_FILE": str(path)})


def test_a_token_file_is_read_when_named(tmp_path):
    path = tmp_path / "tokens.json"
    path.write_text(document(), encoding="utf-8")
    settings = Settings.from_env({"DASH_TOKENS_FILE": str(path)})
    assert settings.resolve("token-reader-0001").agent == "panel-reader"
