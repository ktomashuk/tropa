from fastapi import APIRouter, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncEngine

from tropa.infrastructure.db import is_reachable

router = APIRouter()


@router.get("/health")
async def health(request: Request, response: Response) -> dict[str, str]:
    """`status`: the API process is up. `db`: Postgres answers `SELECT 1` (503 if not)."""
    engine: AsyncEngine = request.app.state.engine
    if await is_reachable(engine):
        return {"status": "ok", "db": "ok"}
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "ok", "db": "error"}
