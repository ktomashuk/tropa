import asyncio

from sqlalchemy import func, select

from tropa.domain.users.value_objects import AuthProvider, DisplayName, ExternalIdentity
from tropa.infrastructure.db import create_engine, create_session_factory
from tropa.infrastructure.orm import UserRow
from tropa.infrastructure.unit_of_work import SqlUnitOfWork


def test_leaving_without_commit_persists_nothing(empty_database_url: str) -> None:
    async def scenario() -> int | None:
        engine = create_engine(empty_database_url)
        factory = create_session_factory(engine)
        try:
            async with SqlUnitOfWork(factory) as uow:
                await uow.users.get_or_create_by_identity(
                    ExternalIdentity(AuthProvider.DEV, "ann"), DisplayName("ann")
                )
            async with factory() as session:
                return await session.scalar(select(func.count()).select_from(UserRow))
        finally:
            await engine.dispose()

    assert asyncio.run(scenario()) == 0
