"""Per-request session helper bound to the engine stored on the app state."""
from __future__ import annotations

from fastapi import FastAPI
from sqlalchemy.orm import Session


def session_for(app: FastAPI) -> Session:
    return app.state.session_factory()
