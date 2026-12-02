"""Pytest fixtures with completely isolated temporary SQLite databases."""

from pathlib import Path
from typing import Generator

from fastapi.testclient import TestClient
import pytest

from app.config import get_settings
from app.database.database import SessionLocal, reset_engine
from app.main import create_app, run_database_migrations
from app.security import public_rate_limiter
from app.services.auth_service import create_admin_user


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Configure an isolated temporary SQLite database and clean caches per test."""
    data_dir = tmp_path / "data"
    backup_dir = data_dir / "backups"
    db_path = data_dir / "test_crm.db"

    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DEBUG", "false")
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.setenv("BACKUP_DIR", str(backup_dir))
    monkeypatch.setenv("TIMEZONE", "Asia/Kolkata")
    monkeypatch.setenv("SESSION_SECRET_KEY", "test-secret-key-at-least-32-characters-long-12345")
    monkeypatch.setenv("LMS_INTEGRATION_ENABLED", "false")
    monkeypatch.setenv("ALLOWED_PUBLIC_ORIGINS", "https://nobethanalytics.com")
    monkeypatch.setenv("PUBLIC_ENQUIRY_RATE_LIMIT", "15/minute")
    monkeypatch.setenv("LOGIN_RATE_LIMIT_ATTEMPTS", "5")
    monkeypatch.setenv("LOGIN_RATE_LIMIT_WINDOW_SECONDS", "300")

    get_settings.cache_clear()
    reset_engine()
    public_rate_limiter.reset()

    app = create_app()
    run_database_migrations()

    db = SessionLocal()
    try:
        admin = create_admin_user(
            db,
            email="admin@nobethanalytics.com",
            full_name="Priya Nair",
            password="Password123",
        )
    finally:
        db.close()

    yield {"app": app, "db_path": db_path, "backup_dir": backup_dir, "admin_email": admin.email}

    reset_engine()
    get_settings.cache_clear()
    public_rate_limiter.reset()


@pytest.fixture()
def client(isolated_env) -> Generator[TestClient, None, None]:
    """Unauthenticated TestClient."""
    with TestClient(isolated_env["app"]) as c:
        yield c


@pytest.fixture()
def auth_client(isolated_env) -> Generator[TestClient, None, None]:
    """Authenticated TestClient with automatic CSRF header injection."""
    with TestClient(isolated_env["app"]) as c:
        resp = c.post(
            "/api/auth/login",
            json={"email": "admin@nobethanalytics.com", "password": "Password123"},
        )
        assert resp.status_code == 200
        csrf = resp.json()["csrf_token"]
        c.headers.update({"X-CSRF-Token": csrf})
        yield c

