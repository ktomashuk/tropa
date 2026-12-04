from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness check. Database status is added in TROP-9."""
    return {"status": "ok"}


def broken() -> int:
    return "not an int"
