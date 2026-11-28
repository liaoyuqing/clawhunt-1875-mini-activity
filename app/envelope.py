"""The single response envelope every endpoint of this service returns."""
from __future__ import annotations

import re
import secrets
from typing import Any

from fastapi import Request

REQUEST_ID_HEADER = "X-Request-Id"

# An inbound request id is echoed back so that a caller can correlate its own log
# lines with ours. It is untrusted input, so it has to look like an identifier
# before it is accepted; anything else is replaced by a fresh one. That keeps a
# hostile value out of the response header, the body and the log line.
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")


def new_request_id() -> str:
    return secrets.token_hex(16)


def request_id_of(request: Request | None) -> str:
    if request is None:
        return new_request_id()
    incoming = request.headers.get(REQUEST_ID_HEADER) or ""
    if REQUEST_ID_PATTERN.match(incoming):
        return incoming
    return new_request_id()


def ok(data: Any, request_id: str) -> dict[str, Any]:
    return {"code": 0, "message": "ok", "data": data, "request_id": request_id}


def fail(code: int, message: str, request_id: str, details: Any = None) -> dict[str, Any]:
    body: dict[str, Any] = {"code": code, "message": message, "data": None, "request_id": request_id}
    if details is not None:
        body["details"] = details
    return body
