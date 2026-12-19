"""Builds Telegram Mini App init data signed the way Telegram signs it, for tests."""

import hashlib
import hmac
from urllib.parse import urlencode


def sign_init_data(fields: dict[str, str], bot_token: str) -> str:
    """`fields` as a URL-encoded query string with a valid `hash` for `bot_token`.

    The hash covers the decoded values: every field sorted by key, `key=value` joined by `\\n`.
    """
    data_check_string = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    signature = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode({**fields, "hash": signature})
