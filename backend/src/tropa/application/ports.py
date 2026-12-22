"""Interfaces the use cases depend on; infrastructure implements them."""

from dataclasses import dataclass
from datetime import datetime
from types import TracebackType
from typing import Protocol, Self

from tropa.domain.users.entities import User
from tropa.domain.users.value_objects import DisplayName, ExternalIdentity, UserId


class Clock(Protocol):
    def now(self) -> datetime:
        """The current time, timezone-aware UTC."""
        ...


@dataclass(frozen=True)
class TelegramUser:
    """A Telegram user as vouched for by verified init data."""

    id: int
    first_name: str
    last_name: str | None
    username: str | None
    auth_date: datetime  # timezone-aware UTC


class TelegramInitDataVerifier(Protocol):
    def verify(self, init_data: str) -> TelegramUser:
        """The user in Mini App `init_data` once its signature checks out.

        Raises `InvalidTelegramData` if the data is malformed, incomplete or wrongly signed.
        Freshness of `auth_date` is not checked here.
        """
        ...


class Users(Protocol):
    async def get_or_create_by_identity(
        self, identity: ExternalIdentity, display_name: DisplayName
    ) -> User:
        """The user signed in with `identity`, created with `display_name` on first sign-in.

        Safe when first sign-ins for one identity race: exactly one user is created.
        For an existing identity the name is updated to `display_name` if the provider
        `owns_display_name`; otherwise the stored name is kept.
        """
        ...

    async def get(self, user_id: UserId) -> User | None: ...


class SessionTokens(Protocol):
    async def issue(self, user_id: UserId, expires_at: datetime) -> str:
        """A new secret token that signs in `user_id` until `expires_at`."""
        ...

    async def resolve(self, token: str, now: datetime) -> UserId | None:
        """The token's user; None if the token is unknown, revoked or expired.

        A token is expired from `now == expires_at` on.
        """
        ...

    async def revoke(self, token: str) -> None:
        """End this session only. Does nothing if the token is unknown."""
        ...


class UnitOfWork(Protocol):
    """One transaction per use case. Leaving `async with` without `commit()` rolls back."""

    # Read-only, so implementations may narrow them to their concrete repository types.
    @property
    def users(self) -> Users: ...

    @property
    def session_tokens(self) -> SessionTokens: ...

    async def __aenter__(self) -> Self: ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...

    async def commit(self) -> None: ...
