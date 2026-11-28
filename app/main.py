"""FastAPI application of the mini-program activity panel."""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.dash import router as dash_router
from app.cache import make_cache
from app.config import Settings
from app.db import make_engine, make_session_factory
from app.envelope import fail, request_id_of
from app.errors import ApiError

API_TITLE = "Member space dashboard — mini-program activity"
API_VERSION = "1.0.0"


def create_app(settings: Settings | None = None, engine=None) -> FastAPI:
    settings = settings or Settings.from_env()
    app = FastAPI(title=API_TITLE, version=API_VERSION)
    app.state.settings = settings
    app.state.engine = engine or make_engine(settings.database_url)
    app.state.session_factory = make_session_factory(app.state.engine)
    app.state.cache = make_cache(settings.redis_url, settings.cache_ttl)

    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status,
            content=fail(exc.code, exc.message, request_id_of(request)),
            headers={"X-Request-Id": request_id_of(request)},
        )

    @app.get("/healthz")
    def healthz() -> dict:
        return {"code": 0, "message": "ok", "data": {"status": "up"}, "request_id": "health"}

    app.include_router(dash_router)
    return app


app = create_app()
