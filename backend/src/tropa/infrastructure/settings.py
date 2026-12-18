from typing import Literal, Self

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Matches docker-compose.yml, so `make db-up && make run` works without a .env.
# Used only when TROPA_ENV is dev or test; prod has no default.
DEV_DATABASE_URL = "postgresql+asyncpg://tropa:tropa@localhost:5432/tropa"


class Settings(BaseSettings):
    """App configuration from `TROPA_*` environment variables (or `backend/.env`)."""

    model_config = SettingsConfigDict(env_prefix="TROPA_", env_file=".env", extra="ignore")

    env: Literal["dev", "test", "prod"] = "dev"
    # Blank means "not set": the validator below fills in DEV_DATABASE_URL or, in prod, fails.
    database_url: str = ""
    # Enables POST /auth/dev (sign in as anyone by name). Never allowed in prod.
    dev_login: bool = False

    @model_validator(mode="before")
    @classmethod
    def _default_database_url_outside_prod(cls, data: object) -> object:
        # pydantic-settings merges env vars, .env and init kwargs into one dict keyed by
        # field name (`env`, `database_url`) before this runs; values are still raw.
        if not isinstance(data, dict):
            return data
        url = data.get("database_url")
        # Whitespace-only counts as unset; non-str values are left for field validation.
        if url is not None and (not isinstance(url, str) or url.strip()):
            return data
        if data.get("env") == "prod":
            raise ValueError("TROPA_DATABASE_URL must be set when TROPA_ENV=prod")
        return {**data, "database_url": DEV_DATABASE_URL}

    @model_validator(mode="after")
    def _no_dev_login_in_prod(self) -> Self:
        if self.env == "prod" and self.dev_login:
            raise ValueError("TROPA_DEV_LOGIN must not be enabled when TROPA_ENV=prod")
        return self
