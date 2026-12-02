"""Application settings, storage status, and safe SQLite backup API routes."""

from pathlib import Path
from fastapi import APIRouter, Depends, Response
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app import __version__
from app.config import get_settings
from app.database.database import check_database_health, get_db
from app.database.models import User
from app.dependencies import require_csrf_protected_user, require_staff_user
from app.exceptions import NotFoundError, ValidationError
from app.services.backup_service import create_sqlite_backup, list_backups

router = APIRouter(prefix="/api/settings", tags=["Settings"])


@router.get("/info")
def get_settings_info(
    _user: User = Depends(require_staff_user),
    _db: Session = Depends(get_db),
):
    """Return safe storage, timezone, LMS mode, and backup metadata (never exposes secrets)."""
    settings = get_settings()
    db_path = settings.resolved_database_path
    db_exists = str(db_path) != ":memory:" and db_path.exists()
    db_size_bytes = db_path.stat().st_size if db_exists else 0

    return {
        "app_name": settings.app_name,
        "version": __version__,
        "environment": settings.app_env,
        "demo_mode": settings.demo_mode,
        "timezone": settings.timezone,
        "database_status": "Connected" if check_database_health() else "Unavailable",
        "database_path": str(settings.database_path),
        "database_size_bytes": db_size_bytes,
        "lms_integration_enabled": settings.lms_integration_enabled,
        "lms_mode_label": (
            "Verified LMS API Integration"
            if settings.lms_integration_enabled
            else "Manual Export & Confirmation"
        ),
        "backups": list_backups(),
    }


@router.post("/backup")
def post_create_backup(
    _user: User = Depends(require_csrf_protected_user),
):
    """Create a safe online SQLite backup in the private backup directory."""
    backup_path = create_sqlite_backup()
    return {
        "success": True,
        "message": f"Verified backup created: {backup_path.name}",
        "filename": backup_path.name,
        "size_bytes": backup_path.stat().st_size,
        "backups": list_backups(),
    }


@router.get("/backups/{filename}")
def download_backup(
    filename: str,
    _user: User = Depends(require_staff_user),
):
    """Download an existing database backup file safely (preventing path traversal)."""
    if "/" in filename or "\\" in filename or ".." in filename or not filename.endswith(".db"):
        raise ValidationError("Invalid backup filename.")
    settings = get_settings()
    target = (settings.resolved_backup_dir / Path(filename).name).resolve()
    backup_root = settings.resolved_backup_dir.resolve()
    if backup_root not in target.parents or not target.exists():
        raise NotFoundError("Backup file not found.")

    return FileResponse(
        path=str(target),
        filename=target.name,
        media_type="application/octet-stream",
    )

