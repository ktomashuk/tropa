from fastapi import FastAPI

from tropa.presentation import health


def create_app() -> FastAPI:
    """Build the FastAPI application. The single place where routers are wired."""
    app = FastAPI(title="Tropa")
    app.include_router(health.router)
    return app
