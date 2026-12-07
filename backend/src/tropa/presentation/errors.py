"""One JSON shape for every error response: `{"error": {"code": ..., "message": ...}}`.

Validation errors (422 `validation_error`) also carry `"details"`: FastAPI's list of field errors.
"""

import logging
from collections.abc import Mapping, Sequence
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

logger = logging.getLogger(__name__)

# Codes for HTTPException statuses that have a name; any other status becomes `http_<status>`.
HTTP_ERROR_CODES = {404: "not_found", 405: "method_not_allowed"}


class ApiError(Exception):
    """Raise from a route to return an error with this status, code and message."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def error_response(
    status_code: int,
    code: str,
    message: str,
    *,
    details: Sequence[Mapping[str, object]] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    error: dict[str, object] = {"code": code, "message": message}
    if details is not None:
        error["details"] = details
    return JSONResponse({"error": error}, status_code=status_code, headers=headers)


async def handle_api_error(_request: Request, exc: ApiError) -> JSONResponse:
    return error_response(exc.status_code, exc.code, exc.message)


def status_phrase(status_code: int) -> str:
    """The standard reason phrase, or `HTTP <status>` for a status HTTPStatus doesn't know."""
    try:
        return HTTPStatus(status_code).phrase
    except ValueError:
        return f"HTTP {status_code}"


async def handle_http_exception(_request: Request, exc: HTTPException) -> JSONResponse:
    """Starlette's HTTPException, which also covers FastAPI's and the router's own 404/405."""
    code = HTTP_ERROR_CODES.get(exc.status_code, f"http_{exc.status_code}")
    # Non-str detail is dropped on purpose: message is a string; routes raise ApiError instead.
    message = exc.detail if isinstance(exc.detail, str) else status_phrase(exc.status_code)
    return error_response(exc.status_code, code, message, headers=exc.headers)


async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    # jsonable_encoder: error `ctx` can hold values json.dumps can't serialize (e.g. exceptions).
    details: Sequence[Mapping[str, object]] = jsonable_encoder(exc.errors())
    return error_response(422, "validation_error", "Request validation failed", details=details)


async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
    return error_response(500, "internal_error", "Internal server error")


def install_error_handlers(app: FastAPI) -> None:
    # Starlette calls every handler as handler(request, exc), so each one takes the request even
    # when it doesn't use it; the unused ones name it `_request`.
    # Registered through the decorator form: add_exception_handler is typed to take handlers
    # of plain `Exception`, so handlers with a narrower parameter would fail mypy.
    app.exception_handler(ApiError)(handle_api_error)
    app.exception_handler(HTTPException)(handle_http_exception)
    app.exception_handler(RequestValidationError)(handle_validation_error)
    app.exception_handler(Exception)(handle_unexpected_error)
