import asyncio

from sqlalchemy import text

from tropa.infrastructure.db import create_engine, create_session_factory


async def _select_one(database_url: str) -> object:
    engine = create_engine(database_url)
    try:
        async with create_session_factory(engine)() as session:
            return await session.scalar(text("SELECT 1"))
    finally:
        await engine.dispose()


def test_session_factory_opens_sessions_that_run_queries(database_url: str) -> None:
    result = asyncio.run(_select_one(database_url))

    assert result == 1
