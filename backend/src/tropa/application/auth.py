"""Sign-in use cases: dev login, current user, logout."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from tropa.application.ports import Clock, UnitOfWork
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


class DevLogin:
    """Sign in by name, for local development: the same name is the same user."""

    def __init__(self, uow: UnitOfWork, clock: Clock) -> None:
        self._uow = uow
        self._clock = clock

    async def __call__(self, name: str) -> LoginResult:
        display_name = DisplayName(name.strip())
        async with self._uow as uow:
            user = await uow.users.get_or_create_by_identity(
                ExternalIdentity(AuthProvider.DEV, display_name.value), display_name
            )
            expires_at = self._clock.now() + DEV_SESSION_TTL
            token = await uow.session_tokens.issue(user.id, expires_at)
            await uow.commit()
        return LoginResult(token, expires_at, user)
