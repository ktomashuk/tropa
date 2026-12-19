import pytest

from tropa.domain.users.errors import InvalidDisplayName
from tropa.domain.users.value_objects import (
    MAX_DISPLAY_NAME_LENGTH,
    AuthProvider,
    DisplayName,
)


def test_display_name_accepts_plain_name() -> None:
    name = DisplayName("alice")

    assert name.value == "alice"


def test_display_name_accepts_max_length() -> None:
    name = DisplayName("a" * MAX_DISPLAY_NAME_LENGTH)

    assert name.value == "a" * MAX_DISPLAY_NAME_LENGTH


def test_display_name_counts_characters_not_bytes() -> None:
    name = DisplayName("Ж" * MAX_DISPLAY_NAME_LENGTH)

    assert name.value == "Ж" * MAX_DISPLAY_NAME_LENGTH


@pytest.mark.parametrize(
    "value",
    ["", " alice", "alice ", "   ", "a" * 33],
    ids=["empty", "leading-space", "trailing-space", "blank", "too-long"],
)
def test_display_name_rejects_invalid_value(value: str) -> None:
    with pytest.raises(InvalidDisplayName):
        DisplayName(value)


@pytest.mark.parametrize(
    ("first", "last", "username", "expected"),
    [
        ("Ann", "Lee", None, "Ann Lee"),
        ("Ann", None, "ann_l", "Ann"),
        ("  ", "Lee", None, "Lee"),
        ("  ", None, "  ann_l  ", "ann_l"),
        ("  ", "  ", "   ", "Player 42"),
        ("a" * 40, None, None, "a" * 32),
        ("a" * 31 + " " + "b" * 8, None, None, "a" * 31),
    ],
    ids=[
        "first-and-last",
        "first-only",
        "blank-first-uses-last",
        "blank-name-uses-stripped-username",
        "nothing-usable-uses-player-id",
        "truncates-to-max",
        "strips-space-exposed-by-cut",
    ],
)
def test_from_telegram_builds_name(
    first: str, last: str | None, username: str | None, expected: str
) -> None:
    name = DisplayName.from_telegram(first, last, username, 42)

    assert name.value == expected


@pytest.mark.parametrize(
    ("provider", "expected"),
    [(AuthProvider.TELEGRAM, True), (AuthProvider.DEV, False)],
    ids=["telegram-owns-name", "dev-does-not"],
)
def test_provider_owns_display_name(provider: AuthProvider, expected: bool) -> None:
    owns = provider.owns_display_name

    assert owns is expected
