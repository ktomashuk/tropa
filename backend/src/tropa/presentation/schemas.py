"""Response bodies shared by several routers."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from tropa.domain.users.entities import User


class UserOut(BaseModel):
    id: UUID
    display_name: str

    @classmethod
    def from_user(cls, user: User) -> "UserOut":
        return cls(id=user.id, display_name=user.display_name.value)


class LoginOut(BaseModel):
    token: str
    expires_at: datetime
    user: UserOut
