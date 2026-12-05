from fastapi.testclient import TestClient

from tropa.infrastructure.settings import Settings
from tropa.presentation.app import create_app


def test_health_reports_db_ok_when_database_is_reachable(database_url: str) -> None:
    with TestClient(create_app(Settings(database_url=database_url))) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok"}


def test_health_reports_db_error_with_503_when_database_is_unreachable() -> None:
    # Nothing listens on port 1, so the connection is refused at once (no DNS, no timeout).
    url = "postgresql+asyncpg://tropa:tropa@127.0.0.1:1/tropa"

    with TestClient(create_app(Settings(database_url=url))) as client:
        response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "ok", "db": "error"}
