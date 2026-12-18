import asyncio
from collections.abc import Callable
from datetime import timedelta

import pytest

from tropa.application.auth import LoginResult, authenticate, log_in_with_dev_name, log_out
from tropa.application.errors import Unauthenticated
from tropa.domain.users.errors import InvalidDisplayName
from tropa.domain.users.value_objects import DisplayName
from tropa_testing.fakes import FakeClock, FakeUnitOfWork


def test_dev_login_issues_a_30_day_session_and_commits() -> None:
    uow, clock = FakeUnitOfWork(), FakeClock()

    result = asyncio.run(log_in_with_dev_name(uow, clock, name="alice"))

    assert result.expires_at == clock.now() + timedelta(days=30)
    assert result.user.display_name == DisplayName("alice")
    assert uow.session_tokens.by_token[result.token] == (result.user.id, result.expires_at)
    assert uow.committed


@pytest.mark.parametrize(
    ("first", "second", "same_user"),
    [("alice", " alice ", True), ("alice", "Alice", False)],
    ids=["surrounding-spaces-ignored", "case-sensitive"],
)
def test_dev_login_identifies_users_by_trimmed_name(
    first: str, second: str, same_user: bool
) -> None:
    uow, clock = FakeUnitOfWork(), FakeClock()

    first_user = asyncio.run(log_in_with_dev_name(uow, clock, name=first)).user
    second_user = asyncio.run(log_in_with_dev_name(uow, clock, name=second)).user

    assert (first_user.id == second_user.id) is same_user


def test_dev_login_rejects_blank_name_without_committing() -> None:
    uow = FakeUnitOfWork()

    with pytest.raises(InvalidDisplayName):
        asyncio.run(log_in_with_dev_name(uow, FakeClock(), name="   "))

    assert not uow.committed
    assert not uow.users.by_id


def test_current_user_returns_the_signed_in_user() -> None:
    uow, clock = FakeUnitOfWork(), FakeClock()
    login = asyncio.run(log_in_with_dev_name(uow, clock, name="alice"))

    user = asyncio.run(authenticate(uow, clock, token=login.token))

    assert user == login.user


def _expire_session(uow: FakeUnitOfWork, clock: FakeClock, login: LoginResult) -> str:
    clock.current += timedelta(days=30)
    return login.token


def _use_unknown_token(uow: FakeUnitOfWork, clock: FakeClock, login: LoginResult) -> str:
    return "garbage"


def _delete_user(uow: FakeUnitOfWork, clock: FakeClock, login: LoginResult) -> str:
    del uow.users.by_id[login.user.id]
    return login.token


@pytest.mark.parametrize(
    "invalidate",
    [_expire_session, _use_unknown_token, _delete_user],
    ids=["expired-session", "unknown-token", "user-gone"],
)
def test_current_user_rejects_token_without_a_live_session_and_user(
    invalidate: Callable[[FakeUnitOfWork, FakeClock, LoginResult], str],
) -> None:
    uow, clock = FakeUnitOfWork(), FakeClock()
    token = invalidate(uow, clock, asyncio.run(log_in_with_dev_name(uow, clock, name="alice")))

    with pytest.raises(Unauthenticated):
        asyncio.run(authenticate(uow, clock, token=token))


def test_logout_ends_the_session_and_commits() -> None:
    login_uow, clock = FakeUnitOfWork(), FakeClock()
    login = asyncio.run(log_in_with_dev_name(login_uow, clock, name="alice"))
    uow = FakeUnitOfWork(login_uow.users, login_uow.session_tokens)

    asyncio.run(log_out(uow, token=login.token))

    assert uow.committed
    with pytest.raises(Unauthenticated):
        asyncio.run(authenticate(uow, clock, token=login.token))


def test_logout_twice_does_not_raise() -> None:
    uow, clock = FakeUnitOfWork(), FakeClock()
    login = asyncio.run(log_in_with_dev_name(uow, clock, name="alice"))

    asyncio.run(log_out(uow, token=login.token))
    asyncio.run(log_out(uow, token=login.token))
