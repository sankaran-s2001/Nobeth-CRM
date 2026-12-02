"""Public website enquiry ingestion service with spam, consent, idempotency, and duplicate protection."""

from typing import Optional

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models import Course, EnquirySubmission, Lead
from app.exceptions import ValidationError
from app.logging_config import logger
from app.schemas.public import (
    DEFAULT_CONSENT_STATEMENT,
    PublicEnquiryCreateRequest,
    PublicEnquiryResponse,
)
from app.services.activity_service import record_activity
from app.services.duplicate_service import find_potential_duplicate_lead
from app.utils.datetime_utils import utc_now
from app.utils.validators import validate_and_normalize_email, validate_and_normalize_phone


def submit_public_enquiry(
    db: Session,
    req: PublicEnquiryCreateRequest,
    *,
    ip_hash: str,
    header_idempotency_key: Optional[str] = None,
) -> PublicEnquiryResponse:
    """
    Process a public website enquiry securely:
    - Honeypot check
    - Consent check
    - Idempotency key deduplication
    - Active course validation
    - Duplicate detection (preserves submission & notifies staff without exposing PII)
    """
    if req.website_url and req.website_url.strip():
        logger.warning(f"Honeypot triggered on public enquiry from ip_hash={ip_hash[:8]}...")
        raise ValidationError("Unable to process submission.", error_code="SPAM_DETECTED")

    if not req.consent_given:
        raise ValidationError(
            "Please confirm your consent to be contacted by Nobeth Analytics.",
            error_code="CONSENT_REQUIRED",
        )

    idem_key = (header_idempotency_key or req.idempotency_key or "").strip() or None
    if idem_key:
        existing_sub = db.execute(
            select(EnquirySubmission).where(EnquirySubmission.idempotency_key == idem_key)
        ).scalar_one_or_none()
        if existing_sub:
            return PublicEnquiryResponse()

    course = db.get(Course, req.course_id)
    if not course or not course.is_active:
        raise ValidationError(
            "Selected course is invalid or not currently accepting enquiries.",
            error_code="INVALID_COURSE",
        )

    display_phone, phone_norm = validate_and_normalize_phone(req.phone)
    cleaned_email, email_norm = validate_and_normalize_email(req.email)

    duplicate = find_potential_duplicate_lead(
        db, phone_normalized=phone_norm, email_normalized=email_norm
    )

    now = utc_now()
    consent_stmt = (req.consent_text or DEFAULT_CONSENT_STATEMENT).strip()[:500]

    try:
        lead = Lead(
            full_name=req.full_name,
            phone=display_phone,
            phone_normalized=phone_norm,
            email=cleaned_email,
            email_normalized=email_norm,
            course_id=course.id,
            course_name_snapshot=course.title,
            source="Website",
            source_details="Public Website Enquiry Form",
            status="New",
            message=req.message,
            preferred_contact_time=req.preferred_contact_time,
            consent_given=True,
            consent_text=consent_stmt,
            consent_at=now,
            is_archived=False,
            potential_duplicate_of_id=duplicate.id if duplicate else None,
            duplicate_resolution_status="unresolved" if duplicate else None,
            created_at=now,
            updated_at=now,
        )
        db.add(lead)
        db.flush()

        sub = EnquirySubmission(
            idempotency_key=idem_key,
            lead_id=lead.id,
            matched_existing_lead_id=duplicate.id if duplicate else None,
            full_name=req.full_name,
            phone=display_phone,
            phone_normalized=phone_norm,
            email=cleaned_email,
            email_normalized=email_norm,
            course_id=course.id,
            message=req.message,
            consent_given=True,
            consent_text=consent_stmt,
            consent_at=now,
            status="flagged_duplicate" if duplicate else "created_lead",
            source_ip_hash=ip_hash,
            created_at=now,
        )
        db.add(sub)

        record_activity(
            db,
            lead_id=lead.id,
            user_id=None,
            activity_type="lead_created",
            summary="Website enquiry received",
            body=req.message,
            metadata={
                "source": "Website",
                "course": course.title,
                "consent_recorded": True,
                "potential_duplicate_of_id": duplicate.id if duplicate else None,
            },
        )
        db.commit()
        logger.info(f"Public enquiry processed into lead_id={lead.id} course_id={course.id}")
    except IntegrityError:
        db.rollback()
        if idem_key:
            return PublicEnquiryResponse()
        raise
    except Exception:
        db.rollback()
        raise

    return PublicEnquiryResponse()

