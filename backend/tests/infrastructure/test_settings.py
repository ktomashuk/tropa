from pathlib import Path

import pytest
from pydantic import ValidationError

from tropa.infrastructure.settings import DEV_DATABASE_URL, Settings


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> pytest.MonkeyPatch:
    """Isolate from the machine: no TROPA_* variables and no `.env` (it is read from the cwd)."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TROPA_ENV", raising=False)
    monkeypatch.delenv("TROPA_DATABASE_URL", raising=False)
    monkeypatch.delenv("TROPA_DEV_LOGIN", raising=False)
    monkeypatch.delenv("TROPA_TELEGRAM_BOT_TOKEN", raising=False)
    return monkeypatch


def test_database_url_is_read_from_tropa_prefixed_env(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("TROPA_DATABASE_URL", "postgresql+asyncpg://u:p@db.example:5432/x")

    settings = Settings()

    assert settings.database_url == "postgresql+asyncpg://u:p@db.example:5432/x"


def test_defaults_to_dev_env_with_compose_database_url(clean_env: pytest.MonkeyPatch) -> None:
    settings = Settings()

    assert settings.env == "dev"
    assert settings.database_url == DEV_DATABASE_URL


def test_test_env_without_database_url_uses_compose_default(
    clean_env: pytest.MonkeyPatch,
) -> None:
    clean_env.setenv("TROPA_ENV", "test")

    settings = Settings()

    assert settings.database_url == DEV_DATABASE_URL


def test_dev_env_with_whitespace_database_url_uses_compose_default(
    clean_env: pytest.MonkeyPatch,
) -> None:
    clean_env.setenv("TROPA_DATABASE_URL", " ")

    settings = Settings()

    assert settings.database_url == DEV_DATABASE_URL


def test_prod_env_without_database_url_fails_naming_the_variable(
    clean_env: pytest.MonkeyPatch,
) -> None:
    clean_env.setenv("TROPA_ENV", "prod")

    with pytest.raises(ValidationError, match="TROPA_DATABASE_URL"):
        Settings()


@pytest.mark.parametrize("blank_url", ["", " ", "\t\n"])
def test_prod_env_with_blank_database_url_fails(
    clean_env: pytest.MonkeyPatch, blank_url: str
) -> None:
    clean_env.setenv("TROPA_ENV", "prod")
    clean_env.setenv("TROPA_DATABASE_URL", blank_url)

    with pytest.raises(ValidationError, match="TROPA_DATABASE_URL"):
        Settings()


def test_prod_env_with_database_url_loads(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("TROPA_ENV", "prod")
    clean_env.setenv("TROPA_DATABASE_URL", "postgresql+asyncpg://u:p@db.example:5432/x")
    clean_env.setenv("TROPA_TELEGRAM_BOT_TOKEN", "123456:prod-bot-token")

    settings = Settings()

    assert settings.env == "prod"
    assert settings.database_url == "postgresql+asyncpg://u:p@db.example:5432/x"
    assert settings.telegram_bot_token == "123456:prod-bot-token"


def test_prod_env_accepts_database_url_passed_as_argument(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("TROPA_ENV", "prod")

    settings = Settings(
        database_url="postgresql+asyncpg://u:p@db.example:5432/x",
        telegram_bot_token="123456:prod-bot-token",
    )

    assert settings.database_url == "postgresql+asyncpg://u:p@db.example:5432/x"


def test_unknown_env_is_rejected(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("TROPA_ENV", "production")
    clean_env.setenv("TROPA_DATABASE_URL", "postgresql+asyncpg://u:p@db.example:5432/x")

    with pytest.raises(ValidationError, match="Input should be 'dev', 'test' or 'prod'"):
        Settings()


def test_prod_env_from_dotenv_file_without_database_url_fails(
    clean_env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / ".env").write_text("TROPA_ENV=prod\n")

    with pytest.raises(ValidationError, match="TROPA_DATABASE_URL"):
        Settings()


def test_dev_login_is_off_by_default(clean_env: pytest.MonkeyPatch) -> None:
    settings = Settings()

    assert settings.dev_login is False


def test_dev_login_is_read_from_env(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("TROPA_DEV_LOGIN", "1")

    settings = Settings()

    assert settings.dev_login is True


def test_prod_env_with_dev_login_fails(clean_env: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError, match="TROPA_DEV_LOGIN"):
        Settings(
            env="prod",
            database_url="postgresql+asyncpg://u:p@db.example:5432/x",
            telegram_bot_token="123456:prod-bot-token",
            dev_login=True,
        )


@pytest.mark.parametrize("blank_token", ["", " \t"], ids=["empty", "whitespace"])
def test_prod_env_with_blank_telegram_bot_token_fails(
    clean_env: pytest.MonkeyPatch, blank_token: str
) -> None:
    with pytest.raises(ValidationError, match="TROPA_TELEGRAM_BOT_TOKEN"):
        Settings(
            env="prod",
            database_url="postgresql+asyncpg://u:p@db.example:5432/x",
            telegram_bot_token=blank_token,
        )
