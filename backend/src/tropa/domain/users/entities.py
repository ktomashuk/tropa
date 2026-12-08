from dataclasses import dataclass

from tropa.domain.users.value_objects import DisplayName, UserId


@dataclass(frozen=True)
class User:
    id: UserId
    display_name: DisplayName
