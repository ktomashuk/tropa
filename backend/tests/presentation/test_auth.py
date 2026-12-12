from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from tropa.infrastructure.settings import Settings
from tropa.presentation.app import create_app
from tropa_testing.fakes import FakeClock


def make_client(
    database_url: str, *, dev_login: bool = True, clock: FakeClock | None = None
) -> TestClient:
    # dev_login is always passed, so an exported TROPA_DEV_LOGIN can't change the outcome.
    return TestClient(
        create_app(Settings(database_url=database_url, dev_login=dev_login), clock=clock)
    )


def sign_in(client: TestClient, name: str = "alice") -> str:
    response = client.post("/auth/dev", json={"name": name})
    assert response.status_code == 200
    token: str = response.json()["token"]
    return token


def assert_unauthorized(response: Response) -> None:
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"
    assert set(response.json()["error"]) == {"code", "message"}


def test_dev_login_returns_session_and_same_name_is_same_user(empty_database_url: str) -> None:
    now = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)
    with make_client(empty_database_url, clock=FakeClock(now)) as client:
        first = client.post("/auth/dev", json={"name": "alice"})
        second = client.post("/auth/dev", json={"name": "alice"})

    assert first.status_code == 200
    body = first.json()
    assert set(body) == {"token", "expires_at", "user"}
    assert body["token"]
    assert datetime.fromisoformat(body["expires_at"]) == now + timedelta(days=30)
    assert body["user"]["display_name"] == "alice"
    assert second.json()["user"]["id"] == body["user"]["id"]
    assert second.json()["token"] != body["token"]


@pytest.mark.parametrize("scheme", ["Bearer", "bearer"])
def test_me_returns_signed_in_user(empty_database_url: str, scheme: str) -> None:
    with make_client(empty_database_url) as client:
        login = client.post("/auth/dev", json={"name": "alice"}).json()

        response = client.get("/me", headers={"Authorization": f"{scheme} {login['token']}"})

    assert response.status_code == 200
    assert response.json() == {"id": login["user"]["id"], "display_name": "alice"}


@pytest.mark.parametrize(
    "authorization",
    [None, "Token x", "Bearer", "Bearer  ", "Bearer unknown-token"],
    ids=["no-header", "other-scheme", "bearer-alone", "bearer-spaces", "unknown-token"],
)
def test_me_rejects_missing_malformed_or_unknown_token(
    database_url: str, authorization: str | None
) -> None:
    headers = {} if authorization is None else {"Authorization": authorization}

    with make_client(database_url) as client:
        response = client.get("/me", headers=headers)

    assert_unauthorized(response)


def test_me_rejects_session_after_it_expires(empty_database_url: str) -> None:
    clock = FakeClock()
    with make_client(empty_database_url, clock=clock) as client:
        token = sign_in(client)
        clock.current += timedelta(days=30)

        response = client.get("/me", headers={"Authorization": f"Bearer {token}"})

    assert_unauthorized(response)


def test_logout_ends_the_session(empty_database_url: str) -> None:
    with make_client(empty_database_url) as client:
        headers = {"Authorization": f"Bearer {sign_in(client)}"}

        logout = client.post("/auth/logout", headers=headers)
        me = client.get("/me", headers=headers)

    assert logout.status_code == 204
    assert logout.content == b""
    assert_unauthorized(me)


@pytest.mark.parametrize(
    "authorization",
    [None, "Token x", "Bearer"],
    ids=["no-header", "other-scheme", "bearer-alone"],
)
def test_logout_rejects_missing_or_malformed_header(
    database_url: str, authorization: str | None
) -> None:
    headers = {} if authorization is None else {"Authorization": authorization}

    with make_client(database_url) as client:
        response = client.post("/auth/logout", headers=headers)

    assert_unauthorized(response)


def test_logout_with_unknown_token_succeeds(database_url: str) -> None:
    with make_client(database_url) as client:
        response = client.post("/auth/logout", headers={"Authorization": "Bearer unknown-token"})

    assert response.status_code == 204


def test_dev_login_rejects_blank_name_with_validation_error(database_url: str) -> None:
    with make_client(database_url) as client:
        response = client.post("/auth/dev", json={"name": "   "})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert isinstance(error["message"], str)


def test_dev_login_is_not_found_when_disabled(database_url: str) -> None:
    with make_client(database_url, dev_login=False) as client:
        response = client.post("/auth/dev", json={"name": "alice"})

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
