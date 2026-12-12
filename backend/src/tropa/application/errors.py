"""Errors the use cases raise; `presentation/` maps them to HTTP responses."""


class Unauthenticated(Exception):
    """The session token is unknown, revoked or expired, or its user no longer exists."""


class InvalidTelegramData(Exception):
    """Telegram init data is malformed, incomplete or not signed by the bot."""


class TelegramDataExpired(Exception):
    """Telegram init data is genuine but older than TELEGRAM_INIT_DATA_MAX_AGE."""
