"""Staff authentication API routes."""

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.database.models import User
from app.dependencies import require_csrf_protected_user, require_staff_user
from app.schemas.auth import ChangePasswordRequest, LoginRequest, UserProfileResponse
from app.schemas.common import MessageResponse
from app.security import clear_session_cookies, get_client_ip, hash_ip, set_session_cookies
from app.services.auth_service import authenticate_staff, change_staff_password, to_user_profile

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """Authenticate staff account and issue HttpOnly session cookie + CSRF token."""
    ip_hash = hash_ip(get_client_ip(request))
    user, session_token, csrf_token = authenticate_staff(
        db,
        email=payload.email,
        password=payload.password,
        ip_hash=ip_hash,
    )
    set_session_cookies(response, session_token, csrf_token)
    return {
        "success": True,
        "message": "Login successful.",
        "user": to_user_profile(user).model_dump(),
        "csrf_token": csrf_token,
    }


@router.post("/logout", response_model=MessageResponse)
def logout(
    response: Response,
    _user: User = Depends(require_csrf_protected_user),
):
    """Log out authenticated staff user and clear session cookies."""
    clear_session_cookies(response)
    return MessageResponse(message="Logged out successfully.")


@router.get("/me", response_model=UserProfileResponse)
def get_me(current_user: User = Depends(require_staff_user)):
    """Return authenticated staff profile."""
    return to_user_profile(current_user)


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    response: Response,
    current_user: User = Depends(require_csrf_protected_user),
    db: Session = Depends(get_db),
):
    """Update password, invalidate prior sessions, and issue a refreshed session."""
    new_session_token, new_csrf = change_staff_password(db, user=current_user, req=payload)
    set_session_cookies(response, new_session_token, new_csrf)
    return {
        "success": True,
        "message": "Password updated successfully.",
        "csrf_token": new_csrf,
    }

