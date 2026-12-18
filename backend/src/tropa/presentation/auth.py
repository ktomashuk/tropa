from typing import Annotated

from fastapi import APIRouter, Depends, status

from tropa.application.auth import log_in_with_dev_name, log_out
from tropa.application.ports import UnitOfWork
from tropa.domain.users.errors import InvalidDisplayName
from tropa.presentation.dependencies import Services, bearer_token, get_services, get_uow
from tropa.presentation.errors import ApiError
from tropa.presentation.schemas import DevLoginInputModel, LoginOutputModel, UserOutputModel

# Registered by create_app only when settings.dev_login is on; otherwise the route is absent (404).
dev_router = APIRouter()
router = APIRouter()


@dev_router.post("/auth/dev")
async def dev_login(
    body: DevLoginInputModel,
    uow: Annotated[UnitOfWork, Depends(get_uow)],
    services: Annotated[Services, Depends(get_services)],
) -> LoginOutputModel:
    """Log in by name, for local development: the same name is the same user."""
    try:
        result = await log_in_with_dev_name(uow, services.clock, name=body.name)
    except InvalidDisplayName as exc:
        raise ApiError(422, "validation_error", str(exc)) from exc
    return LoginOutputModel(
        token=result.token,
        expires_at=result.expires_at,
        user=UserOutputModel.from_user(result.user),
    )


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    token: Annotated[str, Depends(bearer_token)],
    uow: Annotated[UnitOfWork, Depends(get_uow)],
) -> None:
    """End this session. An unknown or already ended token is not an error."""
    await log_out(uow, token=token)
