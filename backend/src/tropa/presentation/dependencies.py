"""Per-request providers for `Depends`: app-wide services, unit of work and the logged-in user.

`create_app` (the composition root) builds `Services` once; everything here is built per request.
"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tropa.application.auth import authenticate
from tropa.application.ports import Clock, TelegramInitDataVerifier, UnitOfWork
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
    telegram_verifier: TelegramInitDataVerifier | None  # None when no bot token is configured


def get_services(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


def get_uow(services: Annotated[Services, Depends(get_services)]) -> UnitOfWork:
    """One unit of work per request (FastAPI caches it, so everything in one request shares it)."""
    return SqlUnitOfWork(services.session_factory)


def bearer_token(authorization: Annotated[str | None, Header()] = None) -> str:
    """The token from `Authorization: Bearer <token>`; the scheme is case-insensitive."""
    parts = (authorization or "").split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise ApiError(401, "unauthorized", "Missing or malformed bearer token")
    return parts[1]


async def current_user(
    token: Annotated[str, Depends(bearer_token)],
    uow: Annotated[UnitOfWork, Depends(get_uow)],
    services: Annotated[Services, Depends(get_services)],
) -> User:
    """The logged-in user, or 401 `unauthorized`. Protected routes declare this dependency."""
    return await authenticate(uow, services.clock, token=token)
