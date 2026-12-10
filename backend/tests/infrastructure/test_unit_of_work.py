import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.ext.asyncio import async_sessionmaker

from tropa.application.ports import UnitOfWork
from tropa.domain.users.entities import User
from tropa.domain.users.value_objects import AuthProvider, DisplayName, ExternalIdentity, UserId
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


def test_entering_again_while_active_raises_and_rolls_back(empty_database_url: str) -> None:
    async def scenario() -> int | None:
        engine = create_engine(empty_database_url)
        factory = create_session_factory(engine)
        uow = SqlUnitOfWork(factory)
        try:
            with pytest.raises(RuntimeError, match="already active"):
                async with uow:
                    await uow.users.get_or_create_by_identity(
                        ExternalIdentity(AuthProvider.DEV, "ann"), DisplayName("ann")
                    )
                    async with uow:
                        pass
            async with factory() as session:
                return await session.scalar(select(func.count()).select_from(UserRow))
        finally:
            await engine.dispose()

    assert asyncio.run(scenario()) == 0


def test_can_be_entered_again_after_exit(empty_database_url: str) -> None:
    identity = ExternalIdentity(AuthProvider.DEV, "ann")

    async def scenario() -> tuple[User, User | None]:
        engine = create_engine(empty_database_url)
        uow = SqlUnitOfWork(create_session_factory(engine))
        try:
            async with uow:
                created = await uow.users.get_or_create_by_identity(identity, DisplayName("ann"))
                await uow.commit()
            async with uow:
                return created, await uow.users.get(created.id)
        finally:
            await engine.dispose()

    created, stored = asyncio.run(scenario())

    assert stored == created


def test_use_before_entering_raises() -> None:
    uow = SqlUnitOfWork(async_sessionmaker())

    with pytest.raises(RuntimeError, match="not active"):
        _ = uow.users
    with pytest.raises(RuntimeError, match="not active"):
        asyncio.run(uow.commit())


def test_use_after_exit_raises(empty_database_url: str) -> None:
    async def scenario() -> None:
        engine = create_engine(empty_database_url)
        uow = SqlUnitOfWork(create_session_factory(engine))
        try:
            async with uow:
                kept_users = uow.users
            with pytest.raises(RuntimeError, match="not active"):
                _ = uow.users
            with pytest.raises(RuntimeError, match="not active"):
                await uow.commit()
            # A repository kept from inside the block must not quietly start a new transaction.
            with pytest.raises(InvalidRequestError, match="permanently closed"):
                await kept_users.get(UserId(uuid4()))
        finally:
            await engine.dispose()

    asyncio.run(scenario())
