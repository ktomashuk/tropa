"""Request and response models for all routers.

Named `<Something>InputModel` (request bodies) and `<Something>OutputModel` (response bodies).
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from tropa.domain.users.entities import User


class DevLoginInputModel(BaseModel):
    name: str


class TelegramLoginInputModel(BaseModel):
    init_data: str


class UserOutputModel(BaseModel):
    id: UUID
    display_name: str

    @classmethod
    def from_user(cls, user: User) -> "UserOutputModel":
        return cls(id=user.id, display_name=user.display_name.value)


class LoginOutputModel(BaseModel):
    token: str
    expires_at: datetime
    user: UserOutputModel
