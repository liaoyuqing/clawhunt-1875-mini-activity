"""Application errors that carry both a business code and an HTTP status."""
from __future__ import annotations


class ApiError(Exception):
    def __init__(self, code: int, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


class Unauthorized(ApiError):
    def __init__(self, message: str = "missing or unknown API token") -> None:
        super().__init__(40301, message, 401)


class Forbidden(ApiError):
    def __init__(self, message: str = "scope dash:read is required") -> None:
        super().__init__(40302, message, 403)


class SiteNotVisible(ApiError):
    def __init__(self, site_id: str) -> None:
        super().__init__(40303, "site %s is not visible to this caller" % site_id, 403)


class InvalidPeriod(ApiError):
    def __init__(self, period: str) -> None:
        super().__init__(42201, "period must be one of 7d, 30d, 90d (got %r)" % period, 422)
