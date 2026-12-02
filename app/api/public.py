"""Public website enquiry API routes (strictly separated from private CRM routes)."""

from typing import Optional
from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.database import get_db
from app.database.models import Course
from app.exceptions import RateLimitError
from app.schemas.public import (
    DEFAULT_CONSENT_STATEMENT,
    PublicEnquiryCreateRequest,
    PublicEnquiryResponse,
)
from app.security import get_client_ip, hash_ip, public_rate_limiter
from app.services.enquiry_service import submit_public_enquiry

router = APIRouter(prefix="/api/public", tags=["Public Enquiry"])


@router.get("/courses")
def list_public_active_courses(db: Session = Depends(get_db)):
    """Return ONLY active course titles/durations for the public website enquiry form."""
    courses = (
        db.execute(
            select(Course)
            .where(Course.is_active.is_(True))
            .order_by(Course.display_order.asc(), Course.id.asc())
        )
        .scalars()
        .all()
    )
    return {
        "courses": [
            {
                "id": c.id,
                "title": c.title,
                "duration_text": c.duration_text,
                "level": c.level,
            }
            for c in courses
        ],
        "consent_statement": DEFAULT_CONSENT_STATEMENT,
    }


@router.post(
    "/enquiries",
    response_model=PublicEnquiryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_public_enquiry(
    payload: PublicEnquiryCreateRequest,
    request: Request,
    x_idempotency_key: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    """Accept a prospective student website enquiry with rate limiting and privacy-safe output."""
    settings = get_settings()
    ip_hash = hash_ip(get_client_ip(request))
    max_req, window_sec = settings.parsed_public_rate_limit
    allowed, retry_after = public_rate_limiter.check_and_record(
        f"public_enquiry:{ip_hash}", max_requests=max_req, window_seconds=window_sec
    )
    if not allowed:
        raise RateLimitError(
            "Too many enquiry submissions. Please wait a minute before trying again.",
            retry_after=retry_after,
        )

    return submit_public_enquiry(
        db,
        payload,
        ip_hash=ip_hash,
        header_idempotency_key=x_idempotency_key,
    )

