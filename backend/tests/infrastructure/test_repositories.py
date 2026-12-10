import asyncio
import hashlib
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tropa.domain.users.entities import User
from tropa.domain.users.value_objects import AuthProvider, DisplayName, ExternalIdentity, UserId
from tropa.infrastructure.db import create_engine, create_session_factory
from tropa.infrastructure.orm import AuthIdentityRow, SessionRow, UserRow
from tropa.infrastructure.unit_of_work import SqlUnitOfWork

NUMBER_OF_RACERS = 10
EXPIRES_AT = datetime(2026, 1, 2, tzinfo=UTC)
BEFORE_EXPIRY = EXPIRES_AT - timedelta(microseconds=1)


@asynccontextmanager
async def _session_factory(database_url: str) -> AsyncGenerator[async_sessionmaker[AsyncSession]]:
    # The default pool (5 + 10 overflow) gives every racer its own connection.
    engine = create_engine(database_url)
    try:
        yield create_session_factory(engine)
    finally:
        await engine.dispose()


async def _sign_in(
    factory: async_sessionmaker[AsyncSession], identity: ExternalIdentity, name: str
) -> User:
    async with SqlUnitOfWork(factory) as uow:
        user = await uow.users.get_or_create_by_identity(identity, DisplayName(name))
        await uow.commit()
    return user


async def _get(factory: async_sessionmaker[AsyncSession], user_id: UserId) -> User | None:
    async with SqlUnitOfWork(factory) as uow:
        return await uow.users.get(user_id)


def test_same_identity_signs_in_as_the_same_user(empty_database_url: str) -> None:
    identity = ExternalIdentity(AuthProvider.DEV, "ann")

    async def scenario() -> tuple[User, User, User | None]:
        async with _session_factory(empty_database_url) as factory:
            first = await _sign_in(factory, identity, "ann")
            second = await _sign_in(factory, identity, "ann")
            return first, second, await _get(factory, first.id)

    first, second, stored = asyncio.run(scenario())

    assert first == second == stored


def test_same_provider_user_id_at_different_providers_are_different_users(
    empty_database_url: str,
) -> None:
    async def scenario() -> tuple[User, User]:
        async with _session_factory(empty_database_url) as factory:
            return (
                await _sign_in(factory, ExternalIdentity(AuthProvider.TELEGRAM, "42"), "Ann"),
                await _sign_in(factory, ExternalIdentity(AuthProvider.DEV, "42"), "Ann"),
            )

    telegram_user, dev_user = asyncio.run(scenario())

    assert telegram_user.id != dev_user.id


@pytest.mark.parametrize(
    ("provider", "expected_name"),
    [(AuthProvider.TELEGRAM, "Bob"), (AuthProvider.DEV, "Ann")],
    ids=["telegram-updates", "dev-keeps-first"],
)
def test_sign_in_again_with_a_new_name(
    empty_database_url: str, provider: AuthProvider, expected_name: str
) -> None:
    identity = ExternalIdentity(provider, "42")

    async def scenario() -> tuple[User, User | None]:
        async with _session_factory(empty_database_url) as factory:
            await _sign_in(factory, identity, "Ann")
            again = await _sign_in(factory, identity, "Bob")
            return again, await _get(factory, again.id)

    again, stored = asyncio.run(scenario())

    assert again.display_name == DisplayName(expected_name)
    assert stored == again


def test_get_returns_none_for_an_unknown_user(empty_database_url: str) -> None:
    async def scenario() -> User | None:
        async with _session_factory(empty_database_url) as factory:
            return await _get(factory, UserId(uuid4()))

    assert asyncio.run(scenario()) is None


def test_concurrent_first_sign_ins_create_exactly_one_user(empty_database_url: str) -> None:
    identity = ExternalIdentity(AuthProvider.TELEGRAM, "42")

    async def sign_in(factory: async_sessionmaker[AsyncSession], start: asyncio.Barrier) -> UserId:
        async with SqlUnitOfWork(factory) as uow:
            await start.wait()  # all racers enter get_or_create_by_identity together
            user = await uow.users.get_or_create_by_identity(identity, DisplayName("Ann"))
            await uow.commit()
        return user.id

    async def scenario() -> tuple[list[UserId], int | None, int | None]:
        async with _session_factory(empty_database_url) as factory:
            start = asyncio.Barrier(NUMBER_OF_RACERS)
            user_ids = await asyncio.gather(
                *(sign_in(factory, start) for _ in range(NUMBER_OF_RACERS))
            )
            async with factory() as session:
                users = await session.scalar(select(func.count()).select_from(UserRow))
                identities = await session.scalar(select(func.count()).select_from(AuthIdentityRow))
            return user_ids, users, identities

    user_ids, users, identities = asyncio.run(scenario())

    assert len(set(user_ids)) == 1
    assert (users, identities) == (1, 1)


async def _create_user(factory: async_sessionmaker[AsyncSession]) -> UserId:
    return (await _sign_in(factory, ExternalIdentity(AuthProvider.DEV, "ann"), "ann")).id


async def _issue(factory: async_sessionmaker[AsyncSession], user_id: UserId) -> str:
    async with SqlUnitOfWork(factory) as uow:
        token = await uow.session_tokens.issue(user_id, EXPIRES_AT)
        await uow.commit()
    return token


async def _resolve(
    factory: async_sessionmaker[AsyncSession], token: str, now: datetime = BEFORE_EXPIRY
) -> UserId | None:
    async with SqlUnitOfWork(factory) as uow:
        return await uow.session_tokens.resolve(token, now)


async def _revoke(factory: async_sessionmaker[AsyncSession], token: str) -> None:
    async with SqlUnitOfWork(factory) as uow:
        await uow.session_tokens.revoke(token)
        await uow.commit()


@pytest.mark.parametrize(
    ("now", "is_valid"),
    [(BEFORE_EXPIRY, True), (EXPIRES_AT, False)],
    ids=["microsecond-before-expiry", "at-expiry"],
)
def test_session_token_resolves_to_its_user_until_expiry(
    empty_database_url: str, now: datetime, is_valid: bool
) -> None:
    async def scenario() -> tuple[UserId, UserId | None]:
        async with _session_factory(empty_database_url) as factory:
            user_id = await _create_user(factory)
            token = await _issue(factory, user_id)
            return user_id, await _resolve(factory, token, now)

    user_id, resolved = asyncio.run(scenario())

    assert resolved == (user_id if is_valid else None)


def test_one_user_can_have_several_sessions(empty_database_url: str) -> None:
    async def scenario() -> tuple[UserId, list[str], list[UserId | None]]:
        async with _session_factory(empty_database_url) as factory:
            user_id = await _create_user(factory)
            tokens = [await _issue(factory, user_id), await _issue(factory, user_id)]
            return user_id, tokens, [await _resolve(factory, token) for token in tokens]

    user_id, tokens, resolved = asyncio.run(scenario())

    assert tokens[0] != tokens[1]
    assert resolved == [user_id, user_id]


def test_revoke_ends_only_the_given_session(empty_database_url: str) -> None:
    async def scenario() -> tuple[UserId, UserId | None, UserId | None]:
        async with _session_factory(empty_database_url) as factory:
            user_id = await _create_user(factory)
            revoked = await _issue(factory, user_id)
            other = await _issue(factory, user_id)
            await _revoke(factory, revoked)
            return user_id, await _resolve(factory, revoked), await _resolve(factory, other)

    user_id, revoked_user, other_user = asyncio.run(scenario())

    assert revoked_user is None
    assert other_user == user_id


def test_unknown_session_token_resolves_to_none_and_can_be_revoked(
    empty_database_url: str,
) -> None:
    async def scenario() -> UserId | None:
        async with _session_factory(empty_database_url) as factory:
            await _revoke(factory, "unknown")  # must not raise
            return await _resolve(factory, "unknown")

    assert asyncio.run(scenario()) is None


def test_only_the_hash_of_a_session_token_is_stored(empty_database_url: str) -> None:
    async def scenario() -> tuple[str, bytes]:
        async with _session_factory(empty_database_url) as factory:
            token = await _issue(factory, await _create_user(factory))
            async with factory() as session:
                return token, (await session.scalars(select(SessionRow.token_hash))).one()

    token, stored = asyncio.run(scenario())

    assert stored == hashlib.sha256(token.encode()).digest()
    assert stored != token.encode()
