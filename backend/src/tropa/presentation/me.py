from typing import Annotated

from fastapi import APIRouter, Depends

from tropa.domain.users.entities import User
from tropa.presentation.dependencies import current_user
from tropa.presentation.schemas import UserOut

router = APIRouter()


@router.get("/me")
async def me(user: Annotated[User, Depends(current_user)]) -> UserOut:
    """The signed-in user."""
    return UserOut.from_user(user)
