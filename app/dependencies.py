"""FastAPI authentication and CSRF security dependencies."""

from typing import Optional, Tuple

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.database.models import User
from app.exceptions import AuthenticationError, AuthorizationError
from app.security import (
    CSRF_COOKIE_NAME,
    CSRF_HEADER_NAME,
    SESSION_COOKIE_NAME,
    decode_session_token,
    verify_csrf_tokens,
)


def _resolve_session_user(request: Request, db: Session) -> Optional[Tuple[User, str]]:
    """Validate signed session cookie and token_version against SQLite."""
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    payload = decode_session_token(token)
    if not payload:
        return None

    user = db.get(User, int(payload["uid"]))
    if not user or not user.is_active:
        return None
    if int(payload.get("tv", -1)) != int(user.token_version):
        return None
    return user, str(payload["csrf"])


def get_optional_user(
    request: Request,
    db: Session = Depends(get_db),
) -> Optional[User]:
    """Return authenticated staff user for HTML page routing, or None."""
    resolved = _resolve_session_user(request, db)
    if not resolved:
        return None
    user, csrf_token = resolved
    request.state.csrf_token = csrf_token
    return user


def require_staff_user(
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    """Require valid authenticated staff session on all private API endpoints."""
    resolved = _resolve_session_user(request, db)
    if not resolved:
        raise AuthenticationError("Authentication required. Please log in.", error_code="UNAUTHORIZED")

    user, csrf_token = resolved
    request.state.csrf_token = csrf_token
    request.state.current_user_id = user.id
    return user


def require_csrf_protected_user(
    request: Request,
    current_user: User = Depends(require_staff_user),
) -> User:
    """Enforce CSRF token verification on state-changing authenticated API requests."""
    if request.method in ("POST", "PATCH", "PUT", "DELETE"):
        session_csrf = getattr(request.state, "csrf_token", "")
        header_csrf = request.headers.get(CSRF_HEADER_NAME)
        cookie_csrf = request.cookies.get(CSRF_COOKIE_NAME)
        if not verify_csrf_tokens(session_csrf, header_csrf, cookie_csrf):
            raise AuthorizationError(
                "Invalid or missing CSRF security token. Refresh the page and try again.",
                error_code="CSRF_INVALID",
            )
    return current_user

