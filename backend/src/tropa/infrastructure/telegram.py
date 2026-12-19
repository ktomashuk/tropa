"""Verifies Telegram Mini App init data by its HMAC signature."""

import hashlib
import hmac
import json
import re
from datetime import UTC, datetime
from urllib.parse import parse_qsl

from tropa.application.errors import InvalidTelegramData
from tropa.application.ports import TelegramUser

_UNIX_TIME = re.compile(r"[0-9]+")


class HmacTelegramInitDataVerifier:
    """Checks init data as in Telegram's "Validating data received via the Mini App".

    The data-check-string is every received field except `hash` (unknown ones included),
    decoded, sorted by key, `key=value` joined by `\\n`. Fields are read only after the
    signature matches. Freshness is not checked here.
    """

    def __init__(self, bot_token: str) -> None:
        self._secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()

    def verify(self, init_data: str) -> TelegramUser:
        fields = self._signed_fields(init_data)
        return _telegram_user(fields.get("user"), _auth_date(fields.get("auth_date")))

    def _signed_fields(self, init_data: str) -> dict[str, str]:
        """The fields except `hash`, if `hash` signs them; duplicate fields are rejected."""
        # keep_blank_values: blank fields are part of what Telegram signs.
        try:
            pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True)
        except ValueError:
            raise InvalidTelegramData("Telegram data is not a query string.") from None
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise InvalidTelegramData("Telegram data repeats a field.")
        received_hash = fields.pop("hash", None)
        if received_hash is None:
            raise InvalidTelegramData("Telegram data has no hash.")
        data_check_string = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
        try:
            expected = hmac.new(self._secret_key, data_check_string.encode(), hashlib.sha256)
            # Compared as bytes: compare_digest rejects non-ASCII str with TypeError.
            valid = hmac.compare_digest(expected.hexdigest().encode(), received_hash.encode())
        except UnicodeEncodeError:  # a lone surrogate in the input has no UTF-8 encoding
            valid = False
        if not valid:
            raise InvalidTelegramData("Telegram data signature does not match.")
        return fields


def _auth_date(raw: str | None) -> datetime:
    if raw is None or not _UNIX_TIME.fullmatch(raw):
        raise InvalidTelegramData("Telegram auth_date is not a Unix time.")
    try:
        return datetime.fromtimestamp(int(raw), UTC)
    except (ValueError, OverflowError, OSError):
        raise InvalidTelegramData("Telegram auth_date is out of range.") from None


def _telegram_user(raw: str | None, auth_date: datetime) -> TelegramUser:
    if raw is None:
        raise InvalidTelegramData("Telegram data has no user.")
    try:
        user: object = json.loads(raw)
    except (ValueError, RecursionError):
        raise InvalidTelegramData("Telegram user is not valid JSON.") from None
    if not isinstance(user, dict):
        raise InvalidTelegramData("Telegram user is not an object.")
    user_id = user.get("id")
    if not isinstance(user_id, int) or isinstance(user_id, bool):
        raise InvalidTelegramData("Telegram user has no integer id.")
    first_name = user.get("first_name")
    if not isinstance(first_name, str):
        raise InvalidTelegramData("Telegram user has no first name.")
    return TelegramUser(
        id=user_id,
        first_name=first_name,
        last_name=_optional_str(user, "last_name"),
        username=_optional_str(user, "username"),
        auth_date=auth_date,
    )


def _optional_str(user: dict[object, object], key: str) -> str | None:
    value = user.get(key)
    if value is None or isinstance(value, str):
        return value
    raise InvalidTelegramData(f"Telegram user {key} is not a string.")
