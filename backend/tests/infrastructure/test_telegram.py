import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qsl, quote, quote_plus, urlencode

import pytest

from tropa.application.errors import InvalidTelegramData
from tropa.application.ports import TelegramUser
from tropa.infrastructure.telegram import HmacTelegramInitDataVerifier
from tropa_testing.telegram import sign_init_data

BOT_TOKEN = "123456:test-bot-token"
AUTH_DATE = "1767225600"  # 2026-01-01T00:00:00Z


def _user(**overrides: object) -> str:
    """The `user` JSON; an override of `...` leaves that key out."""
    user: dict[str, object] = {"id": 42, "first_name": "Ann", "last_name": "Lee", "username": "ann"}
    user.update(overrides)
    # Raw UTF-8 like Telegram sends, not \u escapes.
    return json.dumps(
        {key: value for key, value in user.items() if value is not ...}, ensure_ascii=False
    )


def _fields(**overrides: str) -> dict[str, str]:
    return {
        "auth_date": AUTH_DATE,
        "query_id": "AAHdF6IQAAAAAN0XohDhrOrc",
        "user": _user(),
    } | overrides


def _verify(init_data: str) -> TelegramUser:
    return HmacTelegramInitDataVerifier(BOT_TOKEN).verify(init_data)


def test_verify_returns_the_signed_user() -> None:
    init_data = sign_init_data(_fields(), BOT_TOKEN)

    user = _verify(init_data)

    assert user == TelegramUser(
        id=42,
        first_name="Ann",
        last_name="Lee",
        username="ann",
        auth_date=datetime(2026, 1, 1, tzinfo=UTC),
    )
    assert user.auth_date.utcoffset() == timedelta(0)


def test_verify_returns_none_for_absent_optional_names() -> None:
    init_data = sign_init_data(_fields(user=_user(last_name=..., username=...)), BOT_TOKEN)

    user = _verify(init_data)

    assert (user.last_name, user.username) == (None, None)


@pytest.mark.parametrize("quote_via", [quote_plus, quote], ids=["space-as-plus", "space-as-%20"])
def test_verify_accepts_url_encoded_non_ascii_names(quote_via: Callable[..., str]) -> None:
    signed = sign_init_data(_fields(user=_user(first_name="Иван 🚀", last_name="Пётр")), BOT_TOKEN)
    init_data = urlencode(parse_qsl(signed), quote_via=quote_via)
    # The names travel as percent-encoded UTF-8: И and 🚀.
    assert "%D0%98" in init_data
    assert "%F0%9F%9A%80" in init_data

    user = _verify(init_data)

    assert (user.first_name, user.last_name) == ("Иван 🚀", "Пётр")


def test_verify_accepts_a_signed_empty_field() -> None:
    init_data = sign_init_data(_fields(start_param=""), BOT_TOKEN)

    user = _verify(init_data)

    assert user.id == 42


def test_verify_includes_unknown_fields_in_the_check() -> None:
    fields = _fields(signature="c2lnbmF0dXJl", chat_type="private")
    init_data = sign_init_data(fields, BOT_TOKEN)

    user = _verify(init_data)

    assert user.id == 42


def test_verify_rejects_data_signed_with_another_bot_token() -> None:
    init_data = sign_init_data(_fields(), "654321:other-bot-token")

    with pytest.raises(InvalidTelegramData):
        _verify(init_data)


def _tamper(init_data: str, **changes: str | None) -> str:
    pairs = dict(parse_qsl(init_data))
    for key, value in changes.items():
        if value is None:
            del pairs[key]
        else:
            pairs[key] = value
    return urlencode(pairs)


@pytest.mark.parametrize(
    "changes",
    [
        {"auth_date": "1767225601"},
        {"user": _user(id=43)},
        {"query_id": None},
        {"chat_type": "private"},
        {"hash": "0" * 64},
    ],
    ids=["auth-date-changed", "user-changed", "field-removed", "field-added", "hash-changed"],
)
def test_verify_rejects_data_changed_after_signing(changes: dict[str, str | None]) -> None:
    init_data = _tamper(sign_init_data(_fields(), BOT_TOKEN), **changes)

    with pytest.raises(InvalidTelegramData):
        _verify(init_data)


@pytest.mark.parametrize(
    "init_data",
    [
        "",
        "not a query string",
        urlencode(_fields()),
        sign_init_data(_fields(), BOT_TOKEN) + f"&auth_date={AUTH_DATE}",
        sign_init_data(_fields(), BOT_TOKEN) + "&auth_date=",
        sign_init_data(_fields(), BOT_TOKEN) + "&x=",
        sign_init_data(_fields(), BOT_TOKEN) + "&x=\ud800",
    ],
    ids=[
        "empty",
        "not-a-query-string",
        "missing-hash",
        "duplicate-key",
        "blank-duplicate-key",
        "blank-field-added",
        "lone-surrogate",
    ],
)
def test_verify_rejects_malformed_init_data(init_data: str) -> None:
    with pytest.raises(InvalidTelegramData):
        _verify(init_data)


@pytest.mark.parametrize(
    "fields",
    [
        {"auth_date": AUTH_DATE},
        _fields(user="{not json"),
        _fields(user="[" * 100_000),
        _fields(user="[42]"),
        _fields(user=_user(id=...)),
        _fields(user=_user(id="42")),
        _fields(user=_user(id=True)),
        _fields(user=_user(first_name=...)),
        _fields(user=_user(first_name=7)),
        _fields(user=_user(username=7)),
        {"user": _user()},
        _fields(auth_date="soon"),
        _fields(auth_date="1.5"),
        _fields(auth_date="1_767_225_600"),
        _fields(auth_date="9" * 20),
    ],
    ids=[
        "missing-user",
        "user-not-json",
        "user-too-deeply-nested",
        "user-not-an-object",
        "user-without-id",
        "id-not-int",
        "id-bool",
        "missing-first-name",
        "first-name-not-string",
        "username-not-string",
        "missing-auth-date",
        "auth-date-not-a-number",
        "auth-date-not-integer",
        "auth-date-not-plain-digits",
        "auth-date-out-of-range",
    ],
)
def test_verify_rejects_correctly_signed_but_invalid_fields(fields: dict[str, str]) -> None:
    init_data = sign_init_data(fields, BOT_TOKEN)

    with pytest.raises(InvalidTelegramData):
        _verify(init_data)
