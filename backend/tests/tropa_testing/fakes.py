"""In-memory stand-ins for the ports in `tropa.application.ports`, for use-case tests."""

from datetime import UTC, datetime
from types import TracebackType
from typing import Self
from uuid import uuid4

from tropa.application.ports import TelegramUser
from tropa.domain.users.entities import User
from tropa.domain.users.value_objects import DisplayName, ExternalIdentity, UserId


class FakeClock:
    """A clock that returns `current`; tests set `current` to move time."""

    def __init__(self, now: datetime = datetime(2026, 1, 1, tzinfo=UTC)) -> None:
        self.current = now

    def now(self) -> datetime:
        return self.current


class FakeTelegramVerifier:
    """Vouches for `user` whatever the init data; tests set `user` to change who logs in."""

    def __init__(self, user: TelegramUser) -> None:
        self.user = user

    def verify(self, init_data: str) -> TelegramUser:
        return self.user


class FakeUsers:
    """Users kept in dicts, with the same name rules as the real repository."""

    def __init__(self) -> None:
        self.by_id: dict[UserId, User] = {}
        self.by_identity: dict[ExternalIdentity, UserId] = {}

    async def get_or_create_by_identity(
        self, identity: ExternalIdentity, display_name: DisplayName
    ) -> User:
        user_id = self.by_identity.get(identity)
        if user_id is None:
            user_id = UserId(uuid4())
            self.by_identity[identity] = user_id
            self.by_id[user_id] = User(user_id, display_name)
        elif identity.provider.owns_display_name:
            self.by_id[user_id] = User(user_id, display_name)
        return self.by_id[user_id]

    async def get(self, user_id: UserId) -> User | None:
        return self.by_id.get(user_id)


class FakeSessionTokens:
    """Sessions kept in a dict by raw token, with the same expiry rule as the real store."""

    def __init__(self) -> None:
        self.by_token: dict[str, tuple[UserId, datetime]] = {}

    async def issue(self, user_id: UserId, expires_at: datetime) -> str:
        token = f"token-{uuid4()}"
        self.by_token[token] = (user_id, expires_at)
        return token

    async def resolve(self, token: str, now: datetime) -> UserId | None:
        if token not in self.by_token:
            return None
        user_id, expires_at = self.by_token[token]
        return user_id if now < expires_at else None

    async def revoke(self, token: str) -> None:
        self.by_token.pop(token, None)


class FakeUnitOfWork:
    """Hands out the given repositories and records whether `commit()` was called.

    Writes are not rolled back: tests assert on `committed` instead.
    Nesting raises, as in `SqlUnitOfWork`, so a use case that nests fails its unit tests too.
    """

    def __init__(
        self, users: FakeUsers | None = None, session_tokens: FakeSessionTokens | None = None
    ) -> None:
        self.users = users or FakeUsers()
        self.session_tokens = session_tokens or FakeSessionTokens()
        self.committed = False
        self._active = False

    async def __aenter__(self) -> Self:
        if self._active:
            raise RuntimeError("Unit of work is already active: it cannot be nested or shared")
        self._active = True
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self._active = False

    async def commit(self) -> None:
        self.committed = True
