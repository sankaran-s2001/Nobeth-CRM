"""Transactional admission conversion and enrolled-students management service."""

import json
from typing import List, Optional, Tuple

from sqlalchemy import and_, desc, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.database.models import Admission, Course, Lead, LmsHandoffLog, User
from app.exceptions import ConflictError, NotFoundError, ValidationError
from app.schemas.admission import (
    AdmissionConvertRequest,
    AdmissionResponse,
    AdmissionUpdateRequest,
    LmsHandoffLogResponse,
)
from app.schemas.common import PaginationMeta
from app.services.activity_service import record_activity
from app.services.followup_service import close_pending_followups_for_lead
from app.utils.datetime_utils import format_local_datetime, to_local_datetime, utc_now
from app.utils.validators import normalize_phone_search_query, validate_and_normalize_email


def serialize_admission(admission: Admission) -> AdmissionResponse:
    """Serialize an Admission record and its LMS handoff history."""
    settings = get_settings()
    tz = settings.timezone
    logs = [
        LmsHandoffLogResponse(
            id=log.id,
            action=log.action,
            status_after=log.status_after,
            lms_student_ref=log.lms_student_ref,
            error_message=log.error_message,
            created_at_display=format_local_datetime(log.created_at, tz) or "",
        )
        for log in (admission.handoff_logs or [])
    ]
    adm_date_str = admission.admission_date.strftime("%b %d, %Y").replace(" 0", " ")
    return AdmissionResponse(
        id=admission.id,
        admission_code=admission.admission_code,
        lead_id=admission.lead_id,
        lead_is_archived=bool(admission.lead.is_archived) if admission.lead else False,
        course_id=admission.course_id,
        course_slug=admission.course.slug if admission.course else "",
        student_name=admission.student_name,
        phone=admission.phone,
        email=admission.email,
        course_title=admission.course_name_snapshot,
        admission_date=admission.admission_date,
        admission_date_display=adm_date_str,
        admission_status=admission.admission_status,
        notes=admission.notes,
        lms_handoff_status=admission.lms_handoff_status,
        lms_student_id=admission.lms_student_id,
        lms_enrollment_id=admission.lms_enrollment_id,
        lms_handoff_method=admission.lms_handoff_method,
        lms_last_error=admission.lms_last_error,
        lms_synced_at_display=(
            format_local_datetime(admission.lms_synced_at, tz) if admission.lms_synced_at else None
        ),
        lms_api_enabled=settings.lms_integration_enabled,
        created_at=admission.created_at,
        created_at_display=format_local_datetime(admission.created_at, tz) or "",
        handoff_logs=logs,
    )


def convert_lead_to_admission(
    db: Session, lead_id: int, req: AdmissionConvertRequest, user: User
) -> AdmissionResponse:
    """
    Atomically convert an eligible lead into one confirmed admission record:
    1. Validate lead exists, is active, not Lost, and not already Enrolled.
    2. Validate course exists (and is active if changed).
    3. Create Admission record (DB unique constraint on lead_id prevents duplicates).
    4. Update lead status -> Enrolled.
    5. Close any pending follow-ups cleanly.
    6. Record status_changed and admission_created activities.
    """
    lead = db.get(Lead, lead_id)
    if not lead:
        raise NotFoundError("Lead not found.", error_code="LEAD_NOT_FOUND")
    if lead.is_archived:
        raise ConflictError("Cannot convert an archived lead. Restore the lead first.", error_code="LEAD_ARCHIVED")
    if lead.status == "Lost":
        raise ConflictError("Reopen a Lost lead before converting it to an admission.", error_code="LEAD_LOST")
    if lead.status == "Enrolled":
        raise ConflictError("Lead is already Enrolled.", error_code="ALREADY_ENROLLED")

    existing = db.execute(select(Admission).where(Admission.lead_id == lead.id)).scalar_one_or_none()
    if existing:
        raise ConflictError(
            f"An admission record ({existing.admission_code}) already exists for this lead.",
            error_code="DUPLICATE_ADMISSION",
        )

    target_course_id = req.course_id or lead.course_id
    course = db.get(Course, target_course_id)
    if not course:
        raise ValidationError("Selected course does not exist.", error_code="INVALID_COURSE")
    if req.course_id and req.course_id != lead.course_id and not course.is_active:
        raise ValidationError("Cannot switch admission to an inactive course.", error_code="INACTIVE_COURSE")

    settings = get_settings()
    now = utc_now()
    local_today = to_local_datetime(now, settings.timezone).date()
    adm_date = req.admission_date or local_today

    email_display = lead.email
    if req.email is not None:
        cleaned_email, email_norm = validate_and_normalize_email(req.email)
        lead.email = cleaned_email
        lead.email_normalized = email_norm
        email_display = cleaned_email

    if course.id != lead.course_id:
        old_course_name = lead.course_name_snapshot
        lead.course_id = course.id
        lead.course_name_snapshot = course.title
        record_activity(
            db,
            lead_id=lead.id,
            user_id=user.id,
            activity_type="course_changed",
            summary=f"Course updated during conversion: {old_course_name} -> {course.title}",
        )

    old_status = lead.status
    lead.status = "Enrolled"
    lead.lost_reason = None
    lead.updated_at = now

    try:
        admission = Admission(
            admission_code=f"ADM-PENDING-{lead.id}-{int(now.timestamp())}",
            lead_id=lead.id,
            course_id=course.id,
            student_name=lead.full_name,
            phone=lead.phone,
            phone_normalized=lead.phone_normalized,
            email=email_display,
            course_name_snapshot=course.title,
            admission_date=adm_date,
            admission_status="Confirmed",
            notes=req.notes,
            lms_handoff_status="Ready for Handoff",
            created_by_id=user.id,
            created_at=now,
            updated_at=now,
        )
        db.add(admission)
        db.flush()

        admission.admission_code = f"ADM-{adm_date.year}-{admission.id:04d}"

        closed_count = close_pending_followups_for_lead(
            db,
            lead_id=lead.id,
            user_id=user.id,
            reason=f"Closed automatically upon admission ({admission.admission_code})",
        )

        record_activity(
            db,
            lead_id=lead.id,
            user_id=user.id,
            activity_type="status_changed",
            summary=f"Status changed: {old_status} -> Enrolled",
            metadata={"old_status": old_status, "new_status": "Enrolled"},
        )
        record_activity(
            db,
            lead_id=lead.id,
            user_id=user.id,
            activity_type="admission_created",
            summary=f"Admission confirmed ({admission.admission_code}) for {course.title}",
            body=req.notes,
            metadata={
                "admission_id": admission.id,
                "admission_code": admission.admission_code,
                "course": course.title,
                "admission_date": adm_date.isoformat(),
                "closed_followups": closed_count,
            },
        )
        db.add(
            LmsHandoffLog(
                admission_id=admission.id,
                user_id=user.id,
                action="prepared",
                status_after="Ready for Handoff",
                details_json=json.dumps({"course_slug": course.slug}),
                created_at=now,
            )
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "An admission record already exists for this lead.", error_code="DUPLICATE_ADMISSION"
        ) from exc
    except Exception:
        db.rollback()
        raise

    return get_admission_detail(db, admission.id)


def list_admissions(
    db: Session,
    *,
    search: Optional[str] = None,
    course_id: Optional[int] = None,
    lms_status: Optional[str] = None,
    page: int = 1,
    page_size: int = 25,
) -> Tuple[List[AdmissionResponse], PaginationMeta]:
    """List confirmed admissions with search, course, and LMS handoff filters."""
    settings = get_settings()
    page = max(1, page)
    page_size = max(1, min(settings.max_page_size, page_size))

    filters = []
    if course_id:
        filters.append(Admission.course_id == course_id)
    if lms_status:
        filters.append(Admission.lms_handoff_status == lms_status.strip())
    if search and search.strip():
        q = search.strip()
        q_like = f"%{q.lower()}%"
        phone_q = normalize_phone_search_query(q)
        conds = [
            func.lower(Admission.student_name).like(q_like),
            func.lower(Admission.admission_code).like(q_like),
            func.lower(func.coalesce(Admission.email, "")).like(q_like),
            func.lower(Admission.phone).like(q_like),
        ]
        if phone_q:
            conds.append(Admission.phone_normalized.like(f"%{phone_q}%"))
        filters.append(or_(*conds))

    where_clause = and_(*filters) if filters else True
    total = db.execute(select(func.count(Admission.id)).where(where_clause)).scalar_one()
    total_pages = max(1, (total + page_size - 1) // page_size)
    offset = (page - 1) * page_size

    rows = (
        db.execute(
            select(Admission)
            .options(
                joinedload(Admission.course),
                joinedload(Admission.lead),
                joinedload(Admission.handoff_logs),
            )
            .where(where_clause)
            .order_by(desc(Admission.admission_date), desc(Admission.id))
            .offset(offset)
            .limit(page_size)
        )
        .unique()
        .scalars()
        .all()
    )

    items = [serialize_admission(row) for row in rows]
    meta = PaginationMeta(page=page, page_size=page_size, total=total, total_pages=total_pages)
    return items, meta


def get_admission_detail(db: Session, admission_id: int) -> AdmissionResponse:
    """Fetch a single admission with course, lead link, and LMS handoff logs."""
    adm = (
        db.execute(
            select(Admission)
            .options(
                joinedload(Admission.course),
                joinedload(Admission.lead),
                joinedload(Admission.handoff_logs),
            )
            .where(Admission.id == admission_id)
        )
        .unique()
        .scalar_one_or_none()
    )
    if not adm:
        raise NotFoundError("Admission record not found.", error_code="ADMISSION_NOT_FOUND")
    return serialize_admission(adm)


def update_admission(
    db: Session, admission_id: int, req: AdmissionUpdateRequest, user: User
) -> AdmissionResponse:
    """Controlled update of admission date or notes."""
    adm = db.get(Admission, admission_id)
    if not adm:
        raise NotFoundError("Admission record not found.", error_code="ADMISSION_NOT_FOUND")

    if req.admission_date is not None:
        adm.admission_date = req.admission_date
    if req.notes is not None:
        adm.notes = req.notes

    adm.updated_at = utc_now()
    record_activity(
        db,
        lead_id=adm.lead_id,
        user_id=user.id,
        activity_type="lead_updated",
        summary=f"Admission {adm.admission_code} updated",
        body=req.notes,
    )
    db.commit()
    return get_admission_detail(db, adm.id)

