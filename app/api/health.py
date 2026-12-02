"""Health and readiness endpoints."""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.database.database import check_database_health

router = APIRouter(prefix="/api", tags=["Health"])


@router.get("/health")
def health_check():
    """Liveness probe."""
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "environment": settings.app_env,
    }


@router.get("/ready")
def readiness_check():
    """Readiness probe verifying SQLite database connectivity."""
    try:
        check_database_health()
        return {"status": "ready", "database": "ok"}
    except Exception:
        return JSONResponse(
            status_code=503,
            content={"status": "unavailable", "database": "error"},
        )

