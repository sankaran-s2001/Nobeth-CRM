"""Centralized application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
import secrets
from typing import List, Optional, Tuple
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _resolve_project_path(raw_path: str) -> Path:
    p = Path(raw_path)
    if p.is_absolute():
        return p
    return (PROJECT_ROOT / p).resolve()


class Settings(BaseSettings):
    """Application settings validated via Pydantic."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Nobeth Analytics CRM"
    app_env: str = "development"
    debug: bool = False
    demo_mode: bool = False

    host: str = "127.0.0.1"
    port: int = 8000

    database_path: str = "data/nobeth_crm.db"
    data_dir: str = "data"
    backup_dir: str = "data/backups"

    timezone: str = "Asia/Kolkata"

    session_secret_key: str = Field(default="")
    session_max_age_seconds: int = Field(default=28800, ge=300, le=604800)
    cookie_secure: Optional[bool] = Field(default=None)

    initial_admin_email: Optional[str] = Field(default=None)

    max_request_body_mb: int = Field(default=2, ge=1, le=20)
    default_page_size: int = Field(default=25, ge=5, le=100)
    max_page_size: int = Field(default=100, ge=10, le=200)

    login_rate_limit_attempts: int = Field(default=5, ge=3, le=50)
    login_rate_limit_window_seconds: int = Field(default=300, ge=60, le=3600)
    public_enquiry_rate_limit: str = Field(default="10/minute")
    allowed_public_origins: str = Field(default="")

    lms_integration_enabled: bool = False
    lms_api_base_url: str = Field(default="")
    lms_mentor_email: str = Field(default="")
    lms_mentor_password: str = Field(default="")
    lms_request_timeout_seconds: int = Field(default=15, ge=3, le=60)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        cleaned = (value or "Asia/Kolkata").strip()
        try:
            ZoneInfo(cleaned)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Invalid IANA timezone: {cleaned}") from exc
        return cleaned

    @field_validator("cookie_secure", mode="before")
    @classmethod
    def parse_optional_bool(cls, value):
        if value is None or (isinstance(value, str) and value.strip() == ""):
            return None
        return value

    @model_validator(mode="after")
    def validate_security_and_integrations(self) -> "Settings":
        env = self.app_env.strip().lower()
        self.app_env = env
        if env == "production":
            if self.debug:
                raise ValueError("DEBUG must be false in production.")
            if self.demo_mode:
                raise ValueError("DEMO_MODE cannot be enabled in production.")
            if not self.session_secret_key or len(self.session_secret_key.strip()) < 32:
                raise ValueError(
                    "SESSION_SECRET_KEY must be configured with at least 32 characters in production."
                )
        else:
            if not self.session_secret_key or not self.session_secret_key.strip():
                # Ephemeral secret for local/test runs when .env omits it
                self.session_secret_key = secrets.token_urlsafe(48)

        if self.lms_integration_enabled:
            parsed = urlparse(self.lms_api_base_url.strip())
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                raise ValueError("LMS_API_BASE_URL must be a valid HTTP(S) URL when LMS integration is enabled.")
            if not self.lms_mentor_email.strip() or not self.lms_mentor_password:
                raise ValueError(
                    "LMS_MENTOR_EMAIL and LMS_MENTOR_PASSWORD are required when LMS integration is enabled."
                )
        return self

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def is_testing(self) -> bool:
        return self.app_env == "test"

    @property
    def use_secure_cookies(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.is_production

    @property
    def resolved_data_dir(self) -> Path:
        return _resolve_project_path(self.data_dir)

    @property
    def resolved_database_path(self) -> Path:
        if self.database_path == ":memory:":
            return Path(":memory:")
        return _resolve_project_path(self.database_path)

    @property
    def resolved_backup_dir(self) -> Path:
        return _resolve_project_path(self.backup_dir)

    @property
    def sqlalchemy_database_url(self) -> str:
        if self.database_path == ":memory:":
            return "sqlite:///:memory:"
        return f"sqlite:///{self.resolved_database_path.as_posix()}"

    @property
    def max_request_body_bytes(self) -> int:
        return self.max_request_body_mb * 1024 * 1024

    @property
    def parsed_public_origins(self) -> List[str]:
        origins: List[str] = []
        for raw in (self.allowed_public_origins or "").split(","):
            cleaned = raw.strip().rstrip("/")
            if cleaned and cleaned != "*":
                origins.append(cleaned)
        return origins

    @property
    def parsed_public_rate_limit(self) -> Tuple[int, int]:
        """Parse '<count>/<unit>' rate limit into (max_requests, window_seconds)."""
        raw = (self.public_enquiry_rate_limit or "10/minute").strip().lower()
        try:
            count_str, unit = raw.split("/", 1)
            count = max(1, int(count_str.strip()))
        except ValueError:
            return (10, 60)
        unit_map = {
            "second": 1,
            "sec": 1,
            "minute": 60,
            "min": 60,
            "hour": 3600,
            "hr": 3600,
        }
        return (count, unit_map.get(unit.strip(), 60))


@lru_cache()
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()

