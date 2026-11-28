"""GET /api/dash/mini-activity — the aggregation endpoint of the panel."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.cache import PayloadCache
from app.config import Principal, Settings
from app.deps import get_cache, get_principal, get_registry, get_settings, get_window, require_site
from app.envelope import ok, request_id_of
from app.metrics import calc
from app.metrics.bootstrap import REGISTRY
from app.metrics.period import DEFAULT_PERIOD, Window
from app.metrics.registry import MetricRegistry
from app.session import session_for

router = APIRouter()

SOURCE_TABLES = (
    "s2_crm_contact",
    "s2_crm_event_registration",
    "s2_crm_interaction",
    "s2_crm_member_company",
    "trk_daily_summary",
    "trk_hall_daily",
    "trk_page_daily",
)


def assemble(session: Session, site_id: str, window: Window, registry: MetricRegistry) -> dict:
    """Run the six registered calculations over one session."""
    return {
        "cert_coverage": registry.compute("MC-001", session=session, site_id=site_id, window=window),
        "monthly_active": registry.compute("MC-002", session=session, site_id=site_id, window=window),
        "activity_sources": calc.mau_source_breakdown(session, site_id, window),
        "trend": registry.compute("MC-003", session=session, site_id=site_id, window=window),
        "hall_conversion": registry.compute("MC-004", session=session, site_id=site_id, window=window),
        "event_attendance": registry.compute("MC-005", session=session, site_id=site_id, window=window),
        "top_pages": registry.compute("MC-006", session=session, site_id=site_id, window=window),
    }


@router.get("/api/dash/mini-activity")
def mini_activity(
    request: Request,
    site_id: str = Query(default=""),
    period: str = Query(default=DEFAULT_PERIOD),
    principal: Principal = Depends(get_principal),
    settings: Settings = Depends(get_settings),
    cache: PayloadCache = Depends(get_cache),
    registry: MetricRegistry = Depends(get_registry),
    window: Window = Depends(get_window),
) -> JSONResponse:
    site_id = require_site(principal, site_id)
    request_id = request_id_of(request)
    version = registry.version

    cached = cache.get(site_id, period, version)
    if cached is not None:
        body = ok(cached, request_id)
        body["data"]["meta"]["cache_hit"] = True
        return _respond(body, request_id)

    session = session_for(request.app)
    try:
        data = assemble(session, site_id, window, registry)
    finally:
        session.close()

    data["meta"] = {
        "site_id": site_id,
        "period": window.period,
        "window": {"start": window.start.isoformat(), "end": window.end.isoformat(), "days": window.days},
        "metric_version": version,
        "sources": list(SOURCE_TABLES),
        "cache_hit": False,
    }
    cache.put(site_id, period, version, data)
    return _respond(ok(data, request_id), request_id)


def _respond(body: dict, request_id: str) -> JSONResponse:
    return JSONResponse(content=body, headers={"X-Request-Id": request_id, "Cache-Control": "private, max-age=60"})
