from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from testcontainers.community.postgres import PostgresContainer

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    """URL of a throwaway Postgres 16 (testcontainers) with all migrations applied.

    Needs a running Docker daemon. Without one this fixture errors on purpose:
    DB tests must fail, not silently skip.
    """
    with PostgresContainer("postgres:16", driver="asyncpg") as postgres:
        url = postgres.get_connection_url()
        config = Config(str(BACKEND_DIR / "alembic.ini"))
        config.attributes["configure_logger"] = False  # keep pytest's logging setup intact
        # ConfigParser treats "%" as interpolation, so escape it in the URL.
        config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
        command.upgrade(config, "head")
        yield url
