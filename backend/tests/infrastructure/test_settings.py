import pytest

from tropa.infrastructure.settings import Settings


def test_database_url_is_read_from_tropa_prefixed_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TROPA_DATABASE_URL", "postgresql+asyncpg://u:p@db.example:5432/x")

    settings = Settings()

    assert settings.database_url == "postgresql+asyncpg://u:p@db.example:5432/x"
