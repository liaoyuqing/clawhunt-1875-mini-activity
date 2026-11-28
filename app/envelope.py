"""The single response envelope every endpoint of this service returns."""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import Request

REQUEST_ID_HEADER = "X-Request-Id"


def new_request_id() -> str:
    return uuid.uuid4().hex


def request_id_of(request: Request | None) -> str:
    if request is None:
        return new_request_id()
    incoming = request.headers.get(REQUEST_ID_HEADER)
    if incoming and 0 < len(incoming) <= 64:
        return incoming
    return new_request_id()


def ok(data: Any, request_id: str) -> dict[str, Any]:
    return {"code": 0, "message": "ok", "data": data, "request_id": request_id}


def fail(code: int, message: str, request_id: str, details: Any = None) -> dict[str, Any]:
    body: dict[str, Any] = {"code": code, "message": message, "data": None, "request_id": request_id}
    if details is not None:
        body["details"] = details
    return body
