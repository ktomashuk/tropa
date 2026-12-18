import logging

import pytest
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

from tropa.application.errors import InvalidTelegramData, TelegramDataExpired, Unauthenticated
from tropa.domain.users.errors import InvalidDisplayName
from tropa.infrastructure.settings import Settings
from tropa.presentation.app import create_app
from tropa.presentation.errors import ERROR_RESPONSES, ApiError

# These tests never touch the database; the engine connects lazily, so any URL will do.
UNUSED_DB_URL = "postgresql+asyncpg://tropa:tropa@127.0.0.1:1/tropa"


# Every row of ERROR_RESPONSES, spelled out: a changed status or code fails here, and so does
# a new row without a case below.
MAPPED_ERRORS: list[tuple[type[Exception], int, str]] = [
    (InvalidDisplayName, 422, "validation_error"),
    (Unauthenticated, 401, "unauthorized"),
    (InvalidTelegramData, 401, "invalid_telegram_data"),
    (TelegramDataExpired, 401, "telegram_data_expired"),
]


class UnmappedUnauthenticated(Unauthenticated):
    """A subclass with no row of its own."""


class OwnRowUnauthenticated(Unauthenticated):
    """A subclass that a test gives a row of its own."""


def raise_unauthenticated() -> None:
    raise Unauthenticated("from a dependency")


class Item(BaseModel):
    name: str
    count: int


def make_app() -> FastAPI:
    """The real app plus test-only routes that trigger each kind of error."""
    app = create_app(Settings(database_url=UNUSED_DB_URL))

    @app.post("/test/items")
    async def create_item(item: Item) -> Item:
        return item

    @app.get("/test/crash")
    async def crash() -> None:
        raise RuntimeError("secret")

    @app.get("/test/conflict")
    async def conflict() -> None:
        raise ApiError(409, "conflict_x", "msg")

    @app.get("/test/unknown-status")
    async def unknown_status() -> None:
        raise HTTPException(499, detail={"x": 1})

    @app.get("/test/mapped/{name}")
    async def mapped(name: str) -> None:
        error_type = next(t for t, _, _ in MAPPED_ERRORS if t.__name__ == name)
        raise error_type(f"{name} message")

    @app.get("/test/from-dependency", dependencies=[Depends(raise_unauthenticated)])
    async def from_dependency() -> None:
        return None

    @app.get("/test/subclass")
    async def subclass() -> None:
        raise UnmappedUnauthenticated("subclass message")

    @app.get("/test/value-error")
    async def value_error() -> None:
        raise ValueError("secret")

    return app


def test_unknown_route_returns_not_found() -> None:
    with TestClient(make_app()) as client:
        response = client.get("/nope")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert set(response.json()["error"]) == {"code", "message"}


def test_wrong_method_returns_method_not_allowed_with_allow_header() -> None:
    with TestClient(make_app()) as client:
        response = client.post("/health")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"
    assert response.headers["allow"] == "GET"


def test_invalid_body_returns_validation_error_with_details() -> None:
    with TestClient(make_app()) as client:
        response = client.post("/test/items", json={"name": "x", "count": "many"})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert isinstance(error["message"], str)
    assert error["details"][0]["loc"] == ["body", "count"]


def test_malformed_json_returns_validation_error() -> None:
    with TestClient(make_app()) as client:
        response = client.post(
            "/test/items", content=b"{not json", headers={"content-type": "application/json"}
        )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert response.json()["error"]["details"]


def test_unhandled_exception_returns_internal_error_without_leaking() -> None:
    with TestClient(make_app(), raise_server_exceptions=False) as client:
        response = client.get("/test/crash")

    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "internal_error", "message": "Internal server error"}
    }
    assert "secret" not in response.text


def test_unhandled_exception_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    with TestClient(make_app(), raise_server_exceptions=False) as client:
        client.get("/test/crash")

    logged = [r for r in caplog.records if r.name == "tropa.presentation.errors"]
    assert len(logged) == 1
    assert logged[0].levelno == logging.ERROR
    assert logged[0].exc_info is not None
    assert isinstance(logged[0].exc_info[1], RuntimeError)


def test_api_error_returns_its_status_code_and_message() -> None:
    with TestClient(make_app()) as client:
        response = client.get("/test/conflict")

    assert response.status_code == 409
    assert response.json() == {"error": {"code": "conflict_x", "message": "msg"}}


def test_http_exception_with_unknown_status_gets_generic_message() -> None:
    with TestClient(make_app()) as client:
        response = client.get("/test/unknown-status")

    assert response.status_code == 499
    assert response.json() == {"error": {"code": "http_499", "message": "HTTP 499"}}


def test_every_mapped_error_has_a_case() -> None:
    assert set(ERROR_RESPONSES) == {error_type for error_type, _, _ in MAPPED_ERRORS}


@pytest.mark.parametrize(
    ("error_type", "status", "code"),
    MAPPED_ERRORS,
    ids=[error_type.__name__ for error_type, _, _ in MAPPED_ERRORS],
)
def test_mapped_error_returns_its_status_code_and_message(
    error_type: type[Exception], status: int, code: str
) -> None:
    with TestClient(make_app()) as client:
        response = client.get(f"/test/mapped/{error_type.__name__}")

    assert response.status_code == status
    assert response.json() == {"error": {"code": code, "message": f"{error_type.__name__} message"}}


def test_mapped_error_raised_in_a_dependency_is_mapped() -> None:
    with TestClient(make_app()) as client:
        response = client.get("/test/from-dependency")

    assert response.status_code == 401
    assert response.json() == {"error": {"code": "unauthorized", "message": "from a dependency"}}


def test_subclass_without_own_row_gets_parent_row() -> None:
    with TestClient(make_app()) as client:
        response = client.get("/test/subclass")

    assert response.status_code == 401
    assert response.json() == {"error": {"code": "unauthorized", "message": "subclass message"}}


def test_subclass_with_own_row_gets_its_own_row(monkeypatch: pytest.MonkeyPatch) -> None:
    # Patched before make_app(): install_error_handlers and handle_mapped_error both read it.
    monkeypatch.setattr(
        "tropa.presentation.errors.ERROR_RESPONSES",
        {**ERROR_RESPONSES, OwnRowUnauthenticated: (403, "own_row")},
    )
    app = make_app()

    @app.get("/test/own-row")
    async def own_row() -> None:
        raise OwnRowUnauthenticated("own row message")

    with TestClient(app) as client:
        response = client.get("/test/own-row")

    assert response.status_code == 403
    assert response.json() == {"error": {"code": "own_row", "message": "own row message"}}


def test_builtin_base_of_mapped_error_returns_internal_error() -> None:
    # InvalidDisplayName subclasses ValueError; a plain ValueError must not get its row.
    with TestClient(make_app(), raise_server_exceptions=False) as client:
        response = client.get("/test/value-error")

    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "internal_error", "message": "Internal server error"}
    }
