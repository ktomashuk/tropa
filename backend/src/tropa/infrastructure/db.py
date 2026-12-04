import asyncio

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

# Upper bound for a health ping, so a dead or black-holed database can't hang /health.
PING_TIMEOUT_SECONDS = 2.0


def create_engine(database_url: str) -> AsyncEngine:
    """Async engine for `postgresql+asyncpg://` URLs."""
    return create_async_engine(
        database_url,
        pool_pre_ping=True,
        connect_args={"timeout": PING_TIMEOUT_SECONDS},  # asyncpg connect timeout
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Session factory; `expire_on_commit=False` so objects stay usable after commit."""
    return async_sessionmaker(engine, expire_on_commit=False)


async def is_reachable(engine: AsyncEngine) -> bool:
    """True if `SELECT 1` succeeds within PING_TIMEOUT_SECONDS."""
    try:
        async with asyncio.timeout(PING_TIMEOUT_SECONDS), engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    # OSError covers refused/unreachable sockets that asyncpg raises before SQLAlchemy wraps them.
    except (SQLAlchemyError, OSError, TimeoutError):
        return False
    return True
