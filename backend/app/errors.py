"""API error helpers matching the error body in docs/API.md."""

from __future__ import annotations

from uuid import UUID, uuid4

from fastapi import Request
from fastapi.responses import JSONResponse


class ApiError(Exception):
    """Application error carrying an API error_code and HTTP status."""

    def __init__(self, status_code: int, error_code: str, error: str, retryable: bool = False):
        super().__init__(error)
        self.status_code = status_code
        self.error_code = error_code
        self.error = error
        self.retryable = retryable


def unauthorized_error(message: str) -> ApiError:
    return ApiError(status_code=401, error_code="UNAUTHORIZED", error=message, retryable=False)


def not_found_error(message: str) -> ApiError:
    return ApiError(status_code=404, error_code="NOT_FOUND", error=message, retryable=False)

def forbidden_error(message: str) -> ApiError:
    return ApiError(status_code=403, error_code="FORBIDDEN", error=message, retryable=False)


def validation_error(message: str) -> ApiError:
    return ApiError(status_code=400, error_code="VALIDATION_ERROR", error=message, retryable=False)


async def api_error_handler(request: Request, exc: ApiError) -> JSONResponse:
    """Return the error body defined in docs/API.md."""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error_code": exc.error_code,
            "error": exc.error,
            "retryable": exc.retryable,
            "message_id": str(uuid4()),
        },
    )
