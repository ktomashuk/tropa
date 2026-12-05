import logging

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

from tropa.infrastructure.settings import Settings
from tropa.presentation.app import create_app
from tropa.presentation.errors import ApiError

# These tests never touch the database; the engine connects lazily, so any URL will do.
UNUSED_DB_URL = "postgresql+asyncpg://tropa:tropa@127.0.0.1:1/tropa"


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


def test_http_exception_with_unknown_status_and_non_str_detail() -> None:
    with TestClient(make_app()) as client:
        response = client.get("/test/unknown-status")

    assert response.status_code == 499
    error = response.json()["error"]
    assert error["code"] == "http_499"
    assert isinstance(error["message"], str)
