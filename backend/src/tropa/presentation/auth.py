from typing import Annotated

from fastapi import APIRouter, Depends, status

from tropa.application.auth import log_in_with_dev_name, log_in_with_telegram, log_out
from tropa.application.ports import UnitOfWork
from tropa.presentation.dependencies import Services, bearer_token, get_services, get_uow
from tropa.presentation.errors import ApiError
from tropa.presentation.schemas import (
    DevLoginInputModel,
    LoginOutputModel,
    TelegramLoginInputModel,
    UserOutputModel,
)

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
    result = await log_in_with_dev_name(uow, services.clock, name=body.name)
    return LoginOutputModel(
        token=result.token,
        expires_at=result.expires_at,
        user=UserOutputModel.from_user(result.user),
    )


@router.post("/auth/telegram")
async def telegram_login(
    body: TelegramLoginInputModel,
    uow: Annotated[UnitOfWork, Depends(get_uow)],
    services: Annotated[Services, Depends(get_services)],
) -> LoginOutputModel:
    """Log in with Telegram Mini App init data. 503 when no bot token is configured."""
    if services.telegram_verifier is None:
        raise ApiError(503, "telegram_not_configured", "Telegram login is not configured")
    result = await log_in_with_telegram(
        uow, services.clock, services.telegram_verifier, init_data=body.init_data
    )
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
