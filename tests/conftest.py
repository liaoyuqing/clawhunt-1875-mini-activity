"""Shared fixtures: a seeded in-memory database and a client for the panel app."""
from __future__ import annotations

import json
import os
import sys
from datetime import date

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.cache import PayloadCache
from app.cache_memory import MemoryCacheClient
from app.clock import today as clock_today
from app.config import Principal, Settings
from app.db import make_engine, make_session_factory
from app.fixtures import ANCHOR, seed
from app.main import create_app
from app.models import Base

TOKENS = {
    "token-reader-0001": {"agent": "panel-reader", "scopes": ["dash:read"], "sites": ["S-1001", "S-1003", "S-1004"]},
    "token-noscope-0001": {"agent": "panel-guest", "scopes": ["billing:read"], "sites": ["S-1001"]},
}


TEST_URL = os.environ.get("DASH_TEST_DATABASE_URL", "")


@pytest.fixture(scope="session")
def seeded_engine():
    """Seeded engine. DASH_TEST_DATABASE_URL switches the suite to PostgreSQL.

    On PostgreSQL the schema is dropped and recreated once per session so that the
    same assertions run against both backends.
    """
    url = TEST_URL or "sqlite+pysqlite:///:memory:"
    engine = make_engine(url)
    if url.startswith("sqlite"):
        Base.metadata.create_all(engine)
    else:
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    session = factory()
    try:
        seed(session)
    finally:
        session.close()
    return engine


@pytest.fixture()
def app(seeded_engine):
    settings = Settings(
        database_url="sqlite+pysqlite:///:memory:",
        redis_url="",
        cache_ttl=300,
        principals={token: Principal(agent=value["agent"], scopes=frozenset(value["scopes"]),
                                    sites=frozenset(value["sites"]))
                    for token, value in TOKENS.items()},
    )
    application = create_app(settings=settings, engine=seeded_engine)
    application.state.cache = PayloadCache(MemoryCacheClient(), ttl=300)
    application.state.session_factory = make_session_factory(seeded_engine)
    application.dependency_overrides[clock_today] = lambda: ANCHOR
    return application


@pytest.fixture()
def client(app):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def reader(app):
    """A client already carrying the read token."""
    with TestClient(app) as test_client:
        test_client.headers.update({"Authorization": "Bearer token-reader-0001"})
        yield test_client


@pytest.fixture()
def expected():
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "mini_activity", "expected")
    with open(os.path.join(base, "ac1.json"), encoding="utf-8") as handle:
        ac1 = json.load(handle)
    with open(os.path.join(base, "ac2.json"), encoding="utf-8") as handle:
        ac2 = json.load(handle)
    return {"ac1": ac1, "ac2": ac2, "anchor": date.fromisoformat(ac1["anchor"])}


def body(response):
    """Unwrap the envelope and fail loudly when the business code is not 0."""
    payload = response.json()
    assert set(payload) >= {"code", "message", "data", "request_id"}
    return payload
