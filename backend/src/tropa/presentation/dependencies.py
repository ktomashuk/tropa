"""Per-request providers for `Depends`: unit of work, use cases and the signed-in user.

`create_app` (the composition root) builds `Services` once; everything here is built per request.
"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tropa.application.auth import CurrentUser, DevLogin, Logout
from tropa.application.errors import Unauthenticated
from tropa.application.ports import Clock, UnitOfWork
from tropa.domain.users.entities import User
from tropa.infrastructure.settings import Settings
from tropa.infrastructure.unit_of_work import SqlUnitOfWork
from tropa.presentation.errors import ApiError


@dataclass(frozen=True)
class Services:
    """App-wide objects, built once in `create_app` and kept on `app.state.services`."""

    settings: Settings
    clock: Clock
    session_factory: async_sessionmaker[AsyncSession]


def get_services(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


def get_uow(services: Annotated[Services, Depends(get_services)]) -> UnitOfWork:
    """One unit of work per request (FastAPI caches it, so use cases in one request share it)."""
    return SqlUnitOfWork(services.session_factory)


def get_dev_login(
    uow: Annotated[UnitOfWork, Depends(get_uow)],
    services: Annotated[Services, Depends(get_services)],
) -> DevLogin:
    return DevLogin(uow, services.clock)


def get_current_user_use_case(
    uow: Annotated[UnitOfWork, Depends(get_uow)],
    services: Annotated[Services, Depends(get_services)],
) -> CurrentUser:
    return CurrentUser(uow, services.clock)


def get_logout(uow: Annotated[UnitOfWork, Depends(get_uow)]) -> Logout:
    return Logout(uow)


def bearer_token(authorization: Annotated[str | None, Header()] = None) -> str:
    """The token from `Authorization: Bearer <token>`; the scheme is case-insensitive."""
    parts = (authorization or "").split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise ApiError(401, "unauthorized", "Missing or malformed bearer token")
    return parts[1]


async def current_user(
    token: Annotated[str, Depends(bearer_token)],
    use_case: Annotated[CurrentUser, Depends(get_current_user_use_case)],
) -> User:
    """The signed-in user, or 401 `unauthorized`. Protected routes declare this dependency."""
    try:
        return await use_case(token)
    except Unauthenticated as exc:
        raise ApiError(401, "unauthorized", str(exc)) from exc
