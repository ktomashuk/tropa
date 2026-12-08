import asyncio
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from testcontainers.community.postgres import PostgresContainer

from tropa.infrastructure.db import create_engine
from tropa.infrastructure.orm import Base

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _alembic_config(database_url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.attributes["configure_logger"] = False  # keep pytest's logging setup intact
    # ConfigParser treats "%" as interpolation, so escape it in the URL.
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return config


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    """URL of a throwaway Postgres 16 (testcontainers) with all migrations applied.

    Shared by the whole test session, so tests that write rows use `empty_database_url`.
    Needs a running Docker daemon. Without one this fixture errors on purpose:
    DB tests must fail, not silently skip.
    """
    with PostgresContainer("postgres:16", driver="asyncpg") as postgres:
        url = postgres.get_connection_url()
        command.upgrade(_alembic_config(url), "head")
        yield url


@pytest.fixture
def alembic_config(database_url: str) -> Config:
    """Alembic config pointing at the test database. Leave it at `head` when done."""
    return _alembic_config(database_url)


async def _truncate_all_tables(database_url: str) -> None:
    tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
    engine = create_engine(database_url)
    try:
        async with engine.begin() as connection:
            await connection.execute(text(f"TRUNCATE {tables} CASCADE"))
    finally:
        await engine.dispose()


@pytest.fixture
def empty_database_url(database_url: str) -> str:
    """`database_url` with every table emptied first, so tests don't see each other's rows."""
    asyncio.run(_truncate_all_tables(database_url))
    return database_url
