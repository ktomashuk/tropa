import socket

from fastapi.testclient import TestClient

from tropa.infrastructure.settings import Settings
from tropa.presentation.app import create_app


def _unused_local_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port: int = sock.getsockname()[1]
        return port


def test_health_reports_db_ok_when_database_is_reachable(database_url: str) -> None:
    with TestClient(create_app(Settings(database_url=database_url))) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok"}


def test_health_reports_db_error_with_503_when_database_is_unreachable() -> None:
    url = f"postgresql+asyncpg://tropa:tropa@127.0.0.1:{_unused_local_port()}/tropa"

    with TestClient(create_app(Settings(database_url=url))) as client:
        response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "ok", "db": "error"}
