"""Interfaces the use cases depend on; infrastructure implements them."""

from datetime import datetime
from types import TracebackType
from typing import Protocol, Self

from tropa.domain.users.entities import User
from tropa.domain.users.value_objects import DisplayName, ExternalIdentity, UserId


class Clock(Protocol):
    def now(self) -> datetime:
        """The current time, timezone-aware UTC."""
        ...


class Users(Protocol):
    async def get_or_create_by_identity(
        self, identity: ExternalIdentity, display_name: DisplayName
    ) -> User:
        """The user signed in with `identity`, created with `display_name` on first sign-in.

        Safe when first sign-ins for one identity race: exactly one user is created.
        For an existing Telegram identity the name is updated to `display_name`; dev keeps it.
        """
        ...

    async def get(self, user_id: UserId) -> User | None: ...


class UnitOfWork(Protocol):
    """One transaction per use case. Leaving `async with` without `commit()` rolls back."""

    # Read-only, so implementations may narrow it to their concrete repository type.
    @property
    def users(self) -> Users: ...

    async def __aenter__(self) -> Self: ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...

    async def commit(self) -> None: ...
