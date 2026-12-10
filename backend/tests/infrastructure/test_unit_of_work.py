import asyncio

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from tropa.application.ports import UnitOfWork
from tropa.domain.users.value_objects import AuthProvider, DisplayName, ExternalIdentity
from tropa.infrastructure.db import create_engine, create_session_factory
from tropa.infrastructure.orm import UserRow
from tropa.infrastructure.repositories import SqlUsers
from tropa.infrastructure.unit_of_work import SqlUnitOfWork


def test_satisfies_the_unit_of_work_port() -> None:
    # The check is mypy's: the assignment fails type checking if the port is not satisfied.
    uow: UnitOfWork = SqlUnitOfWork(async_sessionmaker())

    assert isinstance(uow, SqlUnitOfWork)


def test_exposes_the_concrete_repository(empty_database_url: str) -> None:
    async def scenario() -> SqlUsers:
        engine = create_engine(empty_database_url)
        try:
            async with SqlUnitOfWork(create_session_factory(engine)) as uow:
                users: SqlUsers = uow.users  # mypy: typed as SqlUsers, not only the Users port
                return users
        finally:
            await engine.dispose()

    assert isinstance(asyncio.run(scenario()), SqlUsers)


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
