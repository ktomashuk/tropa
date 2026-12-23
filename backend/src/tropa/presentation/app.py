from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from tropa.application.ports import Clock
from tropa.infrastructure.clock import SystemClock
from tropa.infrastructure.db import create_engine, create_session_factory
from tropa.infrastructure.settings import Settings
from tropa.infrastructure.telegram import HmacTelegramInitDataVerifier
from tropa.presentation import auth, health, me
from tropa.presentation.dependencies import Services
from tropa.presentation.errors import install_error_handlers


def create_app(settings: Settings | None = None, *, clock: Clock | None = None) -> FastAPI:
    """Build the FastAPI application: the composition root and the single place routers are wired.

    `clock` defaults to the system clock; tests pass a fake one to control time.
    """
    settings = settings or Settings()
    engine = create_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        yield
        await engine.dispose()

    app = FastAPI(title="Tropa", lifespan=lifespan)
    app.state.engine = engine  # /health pings it directly
    app.state.services = Services(
        settings=settings,
        clock=clock or SystemClock(),
        session_factory=create_session_factory(engine),
        telegram_verifier=(
            HmacTelegramInitDataVerifier(settings.telegram_bot_token)
            if settings.telegram_bot_token
            else None
        ),
    )
    install_error_handlers(app)
    app.include_router(health.router)
    if settings.dev_login:
        app.include_router(auth.dev_router)
    app.include_router(auth.router)
    app.include_router(me.router)
    return app
