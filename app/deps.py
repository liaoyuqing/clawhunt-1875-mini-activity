"""FastAPI dependencies: bearer principal, scope and site visibility, cache, window."""
from __future__ import annotations

from datetime import date

from fastapi import Depends, Header, Request

from app.cache import PayloadCache
from app.clock import today as clock_today
from app.config import Principal, Settings
from app.errors import Forbidden, SiteNotVisible, Unauthorized
from app.metrics.bootstrap import REGISTRY
from app.metrics.period import DEFAULT_PERIOD, resolve
from app.metrics.registry import MetricRegistry

REQUIRED_SCOPE = "dash:read"


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_registry() -> MetricRegistry:
    return REGISTRY


def get_cache(request: Request) -> PayloadCache:
    return request.app.state.cache


def get_principal(
    request: Request,
    authorization: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> Principal:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise Unauthorized()
    token = authorization.split(" ", 1)[1].strip()
    # The look-up is by digest and the shape is checked first, so a hostile header
    # cannot reach the table with an oversized or oddly encoded value.
    principal = settings.resolve(token)
    if principal is None:
        raise Unauthorized("unknown API token")
    if REQUIRED_SCOPE not in principal.scopes:
        raise Forbidden()
    request.state.agent = principal.agent
    return principal


def require_site(principal: Principal, site_id: str) -> str:
    if not site_id:
        raise Forbidden("site_id is required")
    if not principal.can_read_site(site_id):
        raise SiteNotVisible(site_id)
    return site_id


def get_window(period: str = DEFAULT_PERIOD, today: date = Depends(clock_today)):
    return resolve(period, today)
