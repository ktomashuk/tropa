import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from tropa.infrastructure.settings import Settings
from tropa.presentation.app import create_app
from tropa_testing.fakes import FakeClock
from tropa_testing.telegram import sign_init_data

BOT_TOKEN = "123456:test-bot-token"  # fake; the real verifier is built with it
NOW = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)


def make_client(
    database_url: str,
    *,
    dev_login: bool = True,
    telegram_bot_token: str = BOT_TOKEN,
    clock: FakeClock | None = None,
) -> TestClient:
    # Settings are always passed, so exported TROPA_* variables can't change the outcome.
    settings = Settings(
        database_url=database_url, dev_login=dev_login, telegram_bot_token=telegram_bot_token
    )
    return TestClient(create_app(settings, clock=clock))


def telegram_init_data(auth_date: datetime = NOW, first_name: str = "Ann") -> str:
    user = json.dumps({"id": 42, "first_name": first_name, "last_name": "Lee"})
    fields = {"auth_date": str(int(auth_date.timestamp())), "user": user}
    return sign_init_data(fields, BOT_TOKEN)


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


def test_telegram_login_returns_a_session_that_me_accepts(empty_database_url: str) -> None:
    with make_client(empty_database_url, clock=FakeClock(NOW)) as client:
        login = client.post("/auth/telegram", json={"init_data": telegram_init_data()})
        me = client.get("/me", headers={"Authorization": f"Bearer {login.json()['token']}"})

    assert login.status_code == 200
    body = login.json()
    assert datetime.fromisoformat(body["expires_at"]) == NOW + timedelta(hours=24)
    assert body["user"]["display_name"] == "Ann Lee"
    assert me.status_code == 200
    assert me.json() == body["user"]


@pytest.mark.parametrize(
    ("init_data", "code"),
    [
        (telegram_init_data().replace("Ann", "Eve"), "invalid_telegram_data"),
        (
            telegram_init_data(auth_date=NOW - timedelta(hours=24, seconds=1)),
            "telegram_data_expired",
        ),
    ],
    ids=["tampered", "stale"],
)
def test_telegram_login_rejects_tampered_or_stale_init_data(
    database_url: str, init_data: str, code: str
) -> None:
    with make_client(database_url, clock=FakeClock(NOW)) as client:
        response = client.post("/auth/telegram", json={"init_data": init_data})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == code


def test_telegram_login_is_unavailable_without_a_bot_token(database_url: str) -> None:
    with make_client(database_url, telegram_bot_token="") as client:
        response = client.post("/auth/telegram", json={"init_data": telegram_init_data()})

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "telegram_not_configured"
