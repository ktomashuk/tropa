from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App configuration from `TROPA_*` environment variables (or `backend/.env`)."""

    model_config = SettingsConfigDict(env_prefix="TROPA_", env_file=".env", extra="ignore")

    # Matches docker-compose.yml, so `make db-up && make run` works without a .env.
    database_url: str = "postgresql+asyncpg://tropa:tropa@localhost:5432/tropa"
