import asyncio
from datetime import timedelta

import pytest
from application.fakes import FakeClock, FakeUnitOfWork

from tropa.application.auth import DevLogin
from tropa.domain.users.errors import InvalidDisplayName
from tropa.domain.users.value_objects import DisplayName


def test_dev_login_issues_a_30_day_session_and_commits() -> None:
    uow, clock = FakeUnitOfWork(), FakeClock()

    result = asyncio.run(DevLogin(uow, clock)("alice"))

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
    login = DevLogin(uow, clock)

    first_user = asyncio.run(login(first)).user
    second_user = asyncio.run(login(second)).user

    assert (first_user.id == second_user.id) is same_user


def test_dev_login_rejects_blank_name_without_committing() -> None:
    uow = FakeUnitOfWork()

    with pytest.raises(InvalidDisplayName):
        asyncio.run(DevLogin(uow, FakeClock())("   "))

    assert not uow.committed
    assert not uow.users.by_id
