import logging
from collections.abc import Mapping

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas.errors import ErrorDetail, ErrorResponse

logger = logging.getLogger("careerpilot")


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        super().__init__(message)


def _error_response(
    request: Request,
    *,
    status_code: int,
    code: str,
    message: str,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    request_id = request.state.request_id
    body = ErrorResponse(
        error=ErrorDetail(code=code, message=message, request_id=request_id)
    )
    return JSONResponse(
        status_code=status_code,
        content=body.model_dump(),
        headers={**(headers or {}), "X-Request-ID": request_id},
    )


async def api_exception_handler(request: Request, exception: ApiError) -> JSONResponse:
    logger.warning(
        "request rejected",
        extra={
            "request_id": request.state.request_id,
            "status_code": exception.status_code,
            "error_code": exception.code,
        },
    )
    return _error_response(
        request,
        status_code=exception.status_code,
        code=exception.code,
        message=exception.message,
    )


async def http_exception_handler(
    request: Request,
    exception: StarletteHTTPException,
) -> JSONResponse:
    known_errors = {
        401: ("unauthorized", "Unauthorized"),
        403: ("forbidden", "Forbidden"),
        404: ("not_found", "Not found"),
        405: ("method_not_allowed", "Method not allowed"),
        409: ("conflict", "Conflict"),
        429: ("rate_limited", "Too many requests"),
    }
    code, message = known_errors.get(
        exception.status_code,
        ("http_error", "Request failed"),
    )
    logger.warning(
        "request rejected",
        extra={
            "request_id": request.state.request_id,
            "status_code": exception.status_code,
            "error_code": code,
        },
    )
    return _error_response(
        request,
        status_code=exception.status_code,
        code=code,
        message=message,
        headers=exception.headers,
    )


async def validation_exception_handler(
    request: Request,
    _exception: RequestValidationError,
) -> JSONResponse:
    del _exception
    logger.warning(
        "request validation failed",
        extra={
            "request_id": request.state.request_id,
            "status_code": 422,
            "error_code": "validation_error",
        },
    )
    return _error_response(
        request,
        status_code=422,
        code="validation_error",
        message="Request validation failed",
    )


async def unhandled_exception_handler(
    request: Request,
    _exception: Exception,
) -> JSONResponse:
    del _exception
    logger.error(
        "unhandled request error",
        extra={
            "request_id": request.state.request_id,
            "status_code": 500,
            "error_code": "internal_server_error",
        },
    )
    return _error_response(
        request,
        status_code=500,
        code="internal_server_error",
        message="An unexpected error occurred",
    )
