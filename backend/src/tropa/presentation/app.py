from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from tropa.infrastructure.db import create_engine, create_session_factory
from tropa.infrastructure.settings import Settings
from tropa.presentation import health
from tropa.presentation.errors import install_error_handlers


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI application. The single place where routers are wired."""
    settings = settings or Settings()
    engine = create_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        await engine.dispose()

    app = FastAPI(title="Tropa", lifespan=lifespan)
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)
    install_error_handlers(app)
    app.include_router(health.router)
    return app
