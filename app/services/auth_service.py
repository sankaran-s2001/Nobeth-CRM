"""Staff authentication, session management, rate limiting, and CLI provisioning."""

from datetime import timedelta
from typing import Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.models import LoginAttempt, User
from app.exceptions import AuthenticationError, ConflictError, RateLimitError, ValidationError
from app.logging_config import logger
from app.schemas.auth import ChangePasswordRequest, UserProfileResponse
from app.security import (
    create_session_token,
    generate_csrf_token,
    hash_password,
    password_needs_rehash,
    validate_password_strength,
    verify_password,
)
from app.utils.datetime_utils import format_local_datetime, utc_now


def _check_login_rate_limit(db: Session, email_norm: str, ip_hash: str) -> None:
    settings = get_settings()
    cutoff = utc_now() - timedelta(seconds=settings.login_rate_limit_window_seconds)

    email_failures = db.execute(
        select(func.count(LoginAttempt.id)).where(
            LoginAttempt.email_normalized == email_norm,
            LoginAttempt.success.is_(False),
            LoginAttempt.attempted_at >= cutoff,
        )
    ).scalar_one()

    ip_failures = db.execute(
        select(func.count(LoginAttempt.id)).where(
            LoginAttempt.ip_hash == ip_hash,
            LoginAttempt.success.is_(False),
            LoginAttempt.attempted_at >= cutoff,
        )
    ).scalar_one()

    max_attempts = settings.login_rate_limit_attempts
    if email_failures >= max_attempts or ip_failures >= max_attempts * 2:
        logger.warning(f"Login rate limit triggered for ip_hash={ip_hash[:8]}...")
        raise RateLimitError(
            "Too many failed login attempts. Please wait a few minutes before trying again.",
            retry_after=settings.login_rate_limit_window_seconds,
        )


def authenticate_staff(
    db: Session, *, email: str, password: str, ip_hash: str
) -> Tuple[User, str, str]:
    """
    Validate staff credentials with Argon2id and DB-backed rate limiting.
    Returns (user, signed_session_token, csrf_token).
    """
    email_norm = (email or "").strip().lower()
    if not email_norm or not password:
        raise ValidationError("Email and password are required.")

    _check_login_rate_limit(db, email_norm, ip_hash)

    user = db.execute(select(User).where(User.email == email_norm)).scalar_one_or_none()
    valid_password = bool(user and user.is_active and verify_password(password, user.password_hash))

    attempt = LoginAttempt(
        email_normalized=email_norm,
        ip_hash=ip_hash,
        success=valid_password,
        attempted_at=utc_now(),
    )
    db.add(attempt)

    if not valid_password or user is None:
        db.commit()
        logger.info(f"Failed authentication attempt from ip_hash={ip_hash[:8]}...")
        raise AuthenticationError("Invalid email or password.", error_code="INVALID_CREDENTIALS")

    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)

    user.last_login_at = utc_now()
    db.commit()
    db.refresh(user)

    csrf_token = generate_csrf_token()
    session_token = create_session_token(user.id, user.token_version, csrf_token)
    logger.info(f"Staff login succeeded for user_id={user.id}")
    return user, session_token, csrf_token


def change_staff_password(
    db: Session, *, user: User, req: ChangePasswordRequest
) -> Tuple[str, str]:
    """
    Change authenticated staff password and invalidate all prior sessions by bumping token_version.
    Returns refreshed (session_token, csrf_token).
    """
    if not verify_password(req.current_password, user.password_hash):
        raise ValidationError("Current password is incorrect.", error_code="PASSWORD_MISMATCH")

    if verify_password(req.new_password, user.password_hash):
        raise ValidationError("New password must differ from your current password.")

    validate_password_strength(req.new_password)

    now = utc_now()
    user.password_hash = hash_password(req.new_password)
    user.password_changed_at = now
    user.token_version += 1
    user.updated_at = now
    db.commit()
    db.refresh(user)

    csrf_token = generate_csrf_token()
    session_token = create_session_token(user.id, user.token_version, csrf_token)
    logger.info(f"Password updated and prior sessions invalidated for user_id={user.id}")
    return session_token, csrf_token


def to_user_profile(user: User) -> UserProfileResponse:
    """Serialize safe staff user profile."""
    tz = get_settings().timezone
    return UserProfileResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        last_login_display=format_local_datetime(user.last_login_at, tz),
        created_at=user.created_at,
    )


def create_admin_user(db: Session, *, email: str, full_name: str, password: str) -> User:
    """Create the staff administrator account via CLI (never exposed publicly)."""
    email_norm = (email or "").strip().lower()
    cleaned_name = " ".join((full_name or "").strip().split())
    if not email_norm or "@" not in email_norm:
        raise ValidationError("Enter a valid administrator email address.")
    if len(cleaned_name) < 2:
        raise ValidationError("Administrator name must be at least 2 characters.")
    validate_password_strength(password)

    existing = db.execute(select(User).where(User.email == email_norm)).scalar_one_or_none()
    if existing:
        raise ConflictError(f"An account with email '{email_norm}' already exists.")

    now = utc_now()
    user = User(
        email=email_norm,
        full_name=cleaned_name,
        password_hash=hash_password(password),
        role="admin",
        is_active=True,
        token_version=1,
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def reset_admin_password(db: Session, *, email: str, new_password: str) -> User:
    """Reset staff password securely from local CLI and invalidate active sessions."""
    email_norm = (email or "").strip().lower()
    user = db.execute(select(User).where(User.email == email_norm)).scalar_one_or_none()
    if not user:
        raise ValidationError(f"No staff account found for '{email_norm}'.")
    validate_password_strength(new_password)

    now = utc_now()
    user.password_hash = hash_password(new_password)
    user.password_changed_at = now
    user.token_version += 1
    user.updated_at = now
    db.commit()
    db.refresh(user)
    return user


def has_any_admin(db: Session) -> bool:
    """Return True if at least one active staff admin exists."""
    count = db.execute(
        select(func.count(User.id)).where(User.is_active.is_(True))
    ).scalar_one()
    return count > 0

