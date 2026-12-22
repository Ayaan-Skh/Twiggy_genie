from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, bool]:
    """Liveness check used by hosting and keep-alive cron."""
    return {"ok": True}
