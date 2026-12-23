"""Auth use cases: log in with a dev name or Telegram, authenticate a session token, log out."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from tropa.application.errors import TelegramDataExpired, Unauthenticated
from tropa.application.ports import Clock, TelegramInitDataVerifier, UnitOfWork
from tropa.domain.users.entities import User
from tropa.domain.users.value_objects import AuthProvider, DisplayName, ExternalIdentity

DEV_SESSION_TTL = timedelta(days=30)
TELEGRAM_SESSION_TTL = timedelta(hours=24)
TELEGRAM_INIT_DATA_MAX_AGE = timedelta(hours=24)


@dataclass(frozen=True)
class LoginResult:
    token: str
    expires_at: datetime
    user: User


async def log_in_with_dev_name(uow: UnitOfWork, clock: Clock, *, name: str) -> LoginResult:
    """Log in by name, for local development: the same name is the same user."""
    display_name = DisplayName(name.strip())
    async with uow:
        user = await uow.users.get_or_create_by_identity(
            ExternalIdentity(AuthProvider.DEV, display_name.value), display_name
        )
        expires_at = clock.now() + DEV_SESSION_TTL
        token = await uow.session_tokens.issue(user.id, expires_at)
        await uow.commit()
    return LoginResult(token, expires_at, user)


async def log_in_with_telegram(
    uow: UnitOfWork, clock: Clock, verifier: TelegramInitDataVerifier, *, init_data: str
) -> LoginResult:
    """Log in with Mini App init data; data older than TELEGRAM_INIT_DATA_MAX_AGE is rejected."""
    telegram_user = verifier.verify(init_data)
    now = clock.now()
    if now - telegram_user.auth_date > TELEGRAM_INIT_DATA_MAX_AGE:
        raise TelegramDataExpired("Telegram data is too old; reopen the app to log in again.")
    display_name = DisplayName.from_telegram(
        telegram_user.first_name,
        telegram_user.last_name,
        telegram_user.username,
        telegram_user.id,
    )
    async with uow:
        user = await uow.users.get_or_create_by_identity(
            ExternalIdentity(AuthProvider.TELEGRAM, str(telegram_user.id)), display_name
        )
        expires_at = now + TELEGRAM_SESSION_TTL
        token = await uow.session_tokens.issue(user.id, expires_at)
        await uow.commit()
    return LoginResult(token, expires_at, user)


async def authenticate(uow: UnitOfWork, clock: Clock, *, token: str) -> User:
    """Return the user a session token is logged in as. Read-only: never commits."""
    async with uow:
        user_id = await uow.session_tokens.resolve(token, clock.now())
        user = None if user_id is None else await uow.users.get(user_id)
    if user is None:
        raise Unauthenticated("Not signed in or the session has expired")
    return user


async def log_out(uow: UnitOfWork, *, token: str) -> None:
    """End this session. Logging out an unknown, expired or revoked token is not an error."""
    async with uow:
        await uow.session_tokens.revoke(token)
        await uow.commit()
