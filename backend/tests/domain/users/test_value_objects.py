import pytest

from tropa.domain.users.errors import InvalidDisplayName
from tropa.domain.users.value_objects import (
    MAX_DISPLAY_NAME_LENGTH,
    AuthProvider,
    DisplayName,
    ExternalIdentity,
)


def test_display_name_accepts_plain_name() -> None:
    name = DisplayName("alice")

    assert name.value == "alice"


def test_display_name_accepts_max_length() -> None:
    name = DisplayName("a" * MAX_DISPLAY_NAME_LENGTH)

    assert len(name.value) == 32


@pytest.mark.parametrize(
    "value",
    ["", " alice", "alice ", "   ", "a" * 33],
    ids=["empty", "leading-space", "trailing-space", "blank", "too-long"],
)
def test_display_name_rejects_invalid_value(value: str) -> None:
    with pytest.raises(InvalidDisplayName):
        DisplayName(value)


def test_display_name_is_equal_and_hashable_by_value() -> None:
    a = DisplayName("alice")
    b = DisplayName("alice")

    assert a == b
    assert hash(a) == hash(b)
    assert len({a, b}) == 1


def test_external_identity_is_equal_and_hashable_by_value() -> None:
    a = ExternalIdentity(AuthProvider.TELEGRAM, "123")
    b = ExternalIdentity(AuthProvider.TELEGRAM, "123")

    assert a == b
    assert hash(a) == hash(b)
    assert len({a, b}) == 1


def test_external_identity_differs_by_provider() -> None:
    telegram = ExternalIdentity(AuthProvider.TELEGRAM, "123")
    dev = ExternalIdentity(AuthProvider.DEV, "123")

    assert telegram != dev


def test_from_telegram_joins_first_and_last_name() -> None:
    name = DisplayName.from_telegram("Ann", "Lee", None, 1)

    assert name.value == "Ann Lee"


def test_from_telegram_uses_first_name_when_no_last_name() -> None:
    name = DisplayName.from_telegram("Ann", None, "ann_l", 1)

    assert name.value == "Ann"


def test_from_telegram_strips_blank_first_name_before_last_name() -> None:
    name = DisplayName.from_telegram("  ", "Lee", None, 1)

    assert name.value == "Lee"


def test_from_telegram_falls_back_to_username_when_name_is_blank() -> None:
    name = DisplayName.from_telegram("  ", None, "ann_l", 1)

    assert name.value == "ann_l"


def test_from_telegram_strips_username() -> None:
    name = DisplayName.from_telegram("", None, "  ann_l  ", 1)

    assert name.value == "ann_l"


def test_from_telegram_falls_back_to_player_id_when_nothing_usable() -> None:
    name = DisplayName.from_telegram("  ", None, None, 42)

    assert name.value == "Player 42"


def test_from_telegram_treats_blank_username_as_absent() -> None:
    name = DisplayName.from_telegram("  ", "  ", "   ", 42)

    assert name.value == "Player 42"


def test_from_telegram_truncates_long_name_to_max_length() -> None:
    name = DisplayName.from_telegram("a" * 40, None, None, 1)

    assert name.value == "a" * 32


def test_from_telegram_strips_trailing_space_left_by_truncation() -> None:
    name = DisplayName.from_telegram("a" * 31 + " " + "b" * 8, None, None, 1)

    assert name.value == "a" * 31


def test_from_telegram_keeps_non_ascii_name_as_is() -> None:
    name = DisplayName.from_telegram("Иван 🚀", None, None, 1)

    assert name.value == "Иван 🚀"
