from types import TracebackType
from typing import Self

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tropa.infrastructure.repositories import SqlSessionTokens, SqlUsers


class SqlUnitOfWork:
    """One `AsyncSession`, one transaction. Anything not committed is rolled back on exit.

    Can be entered again after exit, but not nested; using it outside `async with` raises.
    """

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory
        self._session: AsyncSession | None = None  # set only inside `async with`

    @property
    def users(self) -> SqlUsers:
        return SqlUsers(self._active_session())

    @property
    def session_tokens(self) -> SqlSessionTokens:
        return SqlSessionTokens(self._active_session())

    async def __aenter__(self) -> Self:
        if self._session is not None:
            raise RuntimeError("Unit of work is already active: it cannot be nested or shared")
        self._session = self._session_factory()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        session = self._active_session()
        self._session = None
        try:
            await session.rollback()
        finally:
            await session.close()

    async def commit(self) -> None:
        await self._active_session().commit()

    def _active_session(self) -> AsyncSession:
        if self._session is None:
            raise RuntimeError("Unit of work is not active: use it inside `async with`")
        return self._session
