from dataclasses import dataclass
from enum import StrEnum
from typing import NewType, assert_never
from uuid import UUID

from tropa.domain.users.errors import InvalidDisplayName

MAX_DISPLAY_NAME_LENGTH = 32

UserId = NewType("UserId", UUID)


class AuthProvider(StrEnum):
    TELEGRAM = "telegram"
    DEV = "dev"

    @property
    def owns_display_name(self) -> bool:
        """Whether this provider is the source of truth for the name, so sign-in updates it."""
        match self:
            case AuthProvider.TELEGRAM:
                return True
            case AuthProvider.DEV:
                return False
            case _:
                assert_never(self)


@dataclass(frozen=True)
class ExternalIdentity:
    """Who a user is at an auth provider (e.g. their Telegram user id)."""

    provider: AuthProvider
    provider_user_id: str


@dataclass(frozen=True)
class DisplayName:
    """A user's visible name: 1..MAX_DISPLAY_NAME_LENGTH code points, no surrounding whitespace."""

    value: str

    def __post_init__(self) -> None:
        if not 1 <= len(self.value) <= MAX_DISPLAY_NAME_LENGTH:
            raise InvalidDisplayName(
                f"Display name must be 1 to {MAX_DISPLAY_NAME_LENGTH} characters long"
            )
        if self.value != self.value.strip():
            raise InvalidDisplayName("Display name must not start or end with whitespace")

    @classmethod
    def from_telegram(
        cls,
        first_name: str,
        last_name: str | None,
        username: str | None,
        telegram_id: int,
    ) -> "DisplayName":
        """Build a name from Telegram profile fields. Never raises: a real user is never locked out.

        Fallback chain: "first last" (or "first"), else username, else "Player <telegram_id>".
        Too long names are cut to MAX_DISPLAY_NAME_LENGTH, dropping any whitespace the cut exposes.
        """
        full_name = first_name if last_name is None else f"{first_name} {last_name}"
        candidate = full_name.strip() or (username or "").strip() or f"Player {telegram_id}"
        return cls(candidate[:MAX_DISPLAY_NAME_LENGTH].strip())
