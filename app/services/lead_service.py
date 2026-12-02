"""Lead management service: CRUD, search, filtering, pagination, pipeline status, archive/restore."""

from datetime import date, datetime
from typing import Dict, List, Optional, Tuple

from sqlalchemy import and_, asc, desc, exists, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.database.models import Admission, Course, EnquirySubmission, FollowUp, Lead, User
from app.exceptions import ConflictError, NotFoundError, ValidationError
from app.schemas.common import PaginationMeta
from app.schemas.lead import (
    DuplicateMatchSummary,
    LeadArchiveRequest,
    LeadCreateRequest,
    LeadDetailResponse,
    LeadDuplicateResolveRequest,
    LeadListItemResponse,
    LeadStatusChangeRequest,
    LeadUpdateRequest,
)
from app.services.activity_service import record_activity
from app.services.duplicate_service import find_potential_duplicate_lead
from app.services.followup_service import close_pending_followups_for_lead
from app.utils.datetime_utils import (
    format_local_date,
    format_local_datetime,
    local_date_range_to_utc,
    local_day_bounds_utc,
    utc_now,
)
from app.utils.validators import (
    normalize_phone_search_query,
    validate_and_normalize_email,
    validate_and_normalize_phone,
)


def _get_next_pending_followups_map(db: Session, lead_ids: List[int]) -> Dict[int, datetime]:
    """Batch-fetch earliest pending follow-up timestamp per lead (zero N+1 queries)."""
    if not lead_ids:
        return {}
    rows = db.execute(
        select(FollowUp.lead_id, func.min(FollowUp.due_at))
        .where(FollowUp.lead_id.in_(lead_ids), FollowUp.status == "Pending")
        .group_by(FollowUp.lead_id)
    ).all()
    return {lead_id: due_at for lead_id, due_at in rows if due_at is not None}


def _serialize_lead_item(
    lead: Lead,
    *,
    next_followup_at: Optional[datetime],
    tz_name: str,
    now_utc: datetime,
) -> LeadListItemResponse:
    return LeadListItemResponse(
        id=lead.id,
        full_name=lead.full_name,
        phone=lead.phone,
        phone_normalized=lead.phone_normalized,
        email=lead.email,
        course_id=lead.course_id,
        course_title=lead.course_name_snapshot,
        source=lead.source,
        status=lead.status,
        is_archived=lead.is_archived,
        next_followup_at=next_followup_at,
        next_followup_display=format_local_date(next_followup_at, tz_name) if next_followup_at else None,
        next_followup_overdue=bool(next_followup_at and next_followup_at < now_utc),
        potential_duplicate_of_id=lead.potential_duplicate_of_id,
        duplicate_resolution_status=lead.duplicate_resolution_status,
        created_at=lead.created_at,
        created_at_display=format_local_datetime(lead.created_at, tz_name) or "",
        updated_at=lead.updated_at,
    )


def create_lead_manual(db: Session, req: LeadCreateRequest, user: User) -> LeadDetailResponse:
    """Create a lead manually from the CRM interface inside a single transaction."""
    course = db.get(Course, req.course_id)
    if not course:
        raise ValidationError("Selected course does not exist.", error_code="INVALID_COURSE")
    if not course.is_active:
        raise ValidationError("Selected course is inactive and cannot be assigned to new leads.", error_code="INACTIVE_COURSE")

    display_phone, phone_norm = validate_and_normalize_phone(req.phone)
    cleaned_email, email_norm = validate_and_normalize_email(req.email)

    duplicate = find_potential_duplicate_lead(
        db, phone_normalized=phone_norm, email_normalized=email_norm
    )

    now = utc_now()
    lead = Lead(
        full_name=req.full_name,
        phone=display_phone,
        phone_normalized=phone_norm,
        email=cleaned_email,
        email_normalized=email_norm,
        course_id=course.id,
        course_name_snapshot=course.title,
        source=req.source,
        source_details=req.source_details,
        status=req.status,
        message=req.message,
        preferred_contact_time=req.preferred_contact_time,
        consent_given=req.consent_given,
        consent_text="Staff-recorded contact consent" if req.consent_given else None,
        consent_at=now if req.consent_given else None,
        is_archived=False,
        potential_duplicate_of_id=duplicate.id if duplicate else None,
        duplicate_resolution_status="unresolved" if duplicate else None,
        created_by_id=user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(lead)
    db.flush()

    record_activity(
        db,
        lead_id=lead.id,
        user_id=user.id,
        activity_type="lead_created",
        summary=f"Lead added manually ({req.source})",
        body=req.message,
        metadata={
            "source": req.source,
            "course": course.title,
            "status": req.status,
            "potential_duplicate_of_id": duplicate.id if duplicate else None,
        },
    )

    if req.initial_note:
        record_activity(
            db,
            lead_id=lead.id,
            user_id=user.id,
            activity_type="note_added",
            summary="Initial note added",
            body=req.initial_note,
        )

    db.commit()
    return get_lead_detail(db, lead.id)


def list_leads(
    db: Session,
    *,
    search: Optional[str] = None,
    status: Optional[str] = None,
    course_id: Optional[int] = None,
    source: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    followup_state: Optional[str] = None,
    archived_mode: str = "active",
    page: int = 1,
    page_size: int = 25,
) -> Tuple[List[LeadListItemResponse], PaginationMeta]:
    """Search, filter, and paginate leads cleanly without loading the entire table."""
    settings = get_settings()
    tz = settings.timezone
    now_utc = utc_now()
    _, end_of_today_utc = local_day_bounds_utc(tz_name=tz, now_utc=now_utc)

    page = max(1, page)
    page_size = max(1, min(settings.max_page_size, page_size))

    filters = []
    if archived_mode == "active":
        filters.append(Lead.is_archived.is_(False))
    elif archived_mode == "archived":
        filters.append(Lead.is_archived.is_(True))
    # "all" applies no archive filter

    if status:
        filters.append(Lead.status == status.strip())
    if course_id:
        filters.append(Lead.course_id == course_id)
    if source:
        filters.append(Lead.source == source.strip())

    if date_from or date_to:
        start_d = date_from or date(2000, 1, 1)
        end_d = date_to or date(2099, 12, 31)
        if start_d > end_d:
            raise ValidationError("Start date cannot be after end date.")
        start_utc, end_utc = local_date_range_to_utc(start_d, end_d, tz_name=tz)
        filters.append(Lead.created_at >= start_utc)
        filters.append(Lead.created_at < end_utc)

    if search and search.strip():
        q = search.strip()
        q_like = f"%{q.lower()}%"
        phone_q = normalize_phone_search_query(q)
        search_conds = [
            func.lower(Lead.full_name).like(q_like),
            func.lower(func.coalesce(Lead.email_normalized, "")).like(q_like),
            func.lower(Lead.phone).like(q_like),
        ]
        if phone_q:
            search_conds.append(Lead.phone_normalized.like(f"%{phone_q}%"))
        filters.append(or_(*search_conds))

    if followup_state:
        fs = followup_state.strip().lower()
        if fs == "overdue":
            filters.append(
                exists().where(
                    and_(
                        FollowUp.lead_id == Lead.id,
                        FollowUp.status == "Pending",
                        FollowUp.due_at < now_utc,
                    )
                )
            )
        elif fs == "due_today":
            filters.append(
                exists().where(
                    and_(
                        FollowUp.lead_id == Lead.id,
                        FollowUp.status == "Pending",
                        FollowUp.due_at >= now_utc,
                        FollowUp.due_at < end_of_today_utc,
                    )
                )
            )
        elif fs == "due":
            filters.append(
                exists().where(
                    and_(
                        FollowUp.lead_id == Lead.id,
                        FollowUp.status == "Pending",
                        FollowUp.due_at < end_of_today_utc,
                    )
                )
            )
        elif fs == "upcoming":
            filters.append(
                exists().where(
                    and_(
                        FollowUp.lead_id == Lead.id,
                        FollowUp.status == "Pending",
                        FollowUp.due_at >= end_of_today_utc,
                    )
                )
            )
        elif fs == "none":
            filters.append(
                ~exists().where(
                    and_(
                        FollowUp.lead_id == Lead.id,
                        FollowUp.status == "Pending",
                    )
                )
            )

    where_clause = and_(*filters) if filters else True

    total = db.execute(select(func.count(Lead.id)).where(where_clause)).scalar_one()
    total_pages = max(1, (total + page_size - 1) // page_size)
    offset = (page - 1) * page_size

    rows = (
        db.execute(
            select(Lead)
            .where(where_clause)
            .order_by(desc(Lead.updated_at), desc(Lead.id))
            .offset(offset)
            .limit(page_size)
        )
        .scalars()
        .all()
    )

    next_map = _get_next_pending_followups_map(db, [r.id for r in rows])
    items = [
        _serialize_lead_item(
            r,
            next_followup_at=next_map.get(r.id),
            tz_name=tz,
            now_utc=now_utc,
        )
        for r in rows
    ]

    meta = PaginationMeta(
        page=page,
        page_size=page_size,
        total=total,
        total_pages=total_pages,
    )
    return items, meta


def get_lead_detail(db: Session, lead_id: int) -> LeadDetailResponse:
    """Retrieve complete lead detail including next follow-up, duplicate reference, and admission link."""
    lead = db.execute(
        select(Lead)
        .options(joinedload(Lead.course), joinedload(Lead.admission))
        .where(Lead.id == lead_id)
    ).scalar_one_or_none()
    if not lead:
        raise NotFoundError("Lead not found.", error_code="LEAD_NOT_FOUND")

    tz = get_settings().timezone
    now_utc = utc_now()
    next_map = _get_next_pending_followups_map(db, [lead.id])
    next_fu = next_map.get(lead.id)

    dup_summary = None
    if lead.potential_duplicate_of_id:
        dup_lead = db.get(Lead, lead.potential_duplicate_of_id)
        if dup_lead:
            dup_summary = DuplicateMatchSummary(
                id=dup_lead.id,
                full_name=dup_lead.full_name,
                phone=dup_lead.phone,
                email=dup_lead.email,
                course_title=dup_lead.course_name_snapshot,
                status=dup_lead.status,
                is_archived=dup_lead.is_archived,
                created_at_display=format_local_datetime(dup_lead.created_at, tz) or "",
            )

    admission = lead.admission
    return LeadDetailResponse(
        id=lead.id,
        full_name=lead.full_name,
        phone=lead.phone,
        phone_normalized=lead.phone_normalized,
        email=lead.email,
        course_id=lead.course_id,
        course_title=lead.course_name_snapshot,
        source=lead.source,
        status=lead.status,
        is_archived=lead.is_archived,
        next_followup_at=next_fu,
        next_followup_display=format_local_date(next_fu, tz) if next_fu else None,
        next_followup_overdue=bool(next_fu and next_fu < now_utc),
        potential_duplicate_of_id=lead.potential_duplicate_of_id,
        duplicate_resolution_status=lead.duplicate_resolution_status,
        created_at=lead.created_at,
        created_at_display=format_local_datetime(lead.created_at, tz) or "",
        updated_at=lead.updated_at,
        source_details=lead.source_details,
        lost_reason=lead.lost_reason,
        message=lead.message,
        preferred_contact_time=lead.preferred_contact_time,
        consent_given=lead.consent_given,
        consent_text=lead.consent_text,
        consent_at_display=format_local_datetime(lead.consent_at, tz) if lead.consent_at else None,
        archived_at_display=format_local_datetime(lead.archived_at, tz) if lead.archived_at else None,
        archived_reason=lead.archived_reason,
        updated_at_display=format_local_datetime(lead.updated_at, tz) or "",
        duplicate_match=dup_summary,
        admission_id=admission.id if admission else None,
        admission_code=admission.admission_code if admission else None,
        lms_handoff_status=admission.lms_handoff_status if admission else None,
    )


def _apply_status_transition(
    db: Session,
    *,
    lead: Lead,
    new_status: str,
    reason: Optional[str],
    user: User,
) -> None:
    """Validate and record a lead status change inside the caller's transaction."""
    if new_status == lead.status:
        return

    if new_status == "Enrolled":
        raise ValidationError(
            "Use the Convert to Admission workflow to mark a lead as Enrolled.",
            error_code="REQUIRES_ADMISSION_CONVERSION",
        )

    if lead.status == "Enrolled":
        raise ConflictError(
            "Enrolled leads already have an admission record and cannot change status here.",
            error_code="LEAD_ALREADY_ENROLLED",
        )

    if new_status == "Lost" and not (reason and len(reason.strip()) >= 2):
        raise ValidationError("A reason is required when marking a lead as Lost.", error_code="LOST_REASON_REQUIRED")

    old_status = lead.status
    old_lost_reason = lead.lost_reason
    lead.status = new_status

    if new_status == "Lost":
        lead.lost_reason = reason.strip()
        close_pending_followups_for_lead(
            db,
            lead_id=lead.id,
            user_id=user.id,
            reason=f"Closed automatically when lead marked Lost ({lead.lost_reason})",
        )
    else:
        lead.lost_reason = None

    summary = f"Status changed: {old_status} -> {new_status}"
    if old_status == "Lost":
        summary = f"Lead reopened: {old_status} -> {new_status}"

    record_activity(
        db,
        lead_id=lead.id,
        user_id=user.id,
        activity_type="status_changed",
        summary=summary,
        body=reason,
        metadata={
            "old_status": old_status,
            "new_status": new_status,
            "reason": reason,
            "previous_lost_reason": old_lost_reason,
        },
    )


def update_lead(db: Session, lead_id: int, req: LeadUpdateRequest, user: User) -> LeadDetailResponse:
    """Update editable lead fields and log all significant changes atomically."""
    lead = db.get(Lead, lead_id)
    if not lead:
        raise NotFoundError("Lead not found.", error_code="LEAD_NOT_FOUND")
    if lead.is_archived:
        raise ConflictError("Cannot edit an archived lead. Restore the lead first.", error_code="LEAD_ARCHIVED")

    changes: Dict[str, Dict[str, Optional[str]]] = {}

    if req.full_name is not None and req.full_name != lead.full_name:
        changes["full_name"] = {"old": lead.full_name, "new": req.full_name}
        lead.full_name = req.full_name

    if req.phone is not None:
        display_phone, phone_norm = validate_and_normalize_phone(req.phone)
        if phone_norm != lead.phone_normalized or display_phone != lead.phone:
            changes["phone"] = {"old": lead.phone, "new": display_phone}
            lead.phone = display_phone
            lead.phone_normalized = phone_norm

    if req.email is not None:
        cleaned_email, email_norm = validate_and_normalize_email(req.email)
        if email_norm != lead.email_normalized:
            changes["email"] = {"old": lead.email, "new": cleaned_email}
            lead.email = cleaned_email
            lead.email_normalized = email_norm

    if req.course_id is not None and req.course_id != lead.course_id:
        new_course = db.get(Course, req.course_id)
        if not new_course:
            raise ValidationError("Selected course does not exist.", error_code="INVALID_COURSE")
        if not new_course.is_active:
            raise ValidationError("Selected course is inactive.", error_code="INACTIVE_COURSE")
        old_course_name = lead.course_name_snapshot
        lead.course_id = new_course.id
        lead.course_name_snapshot = new_course.title
        record_activity(
            db,
            lead_id=lead.id,
            user_id=user.id,
            activity_type="course_changed",
            summary=f"Course interest updated: {old_course_name} -> {new_course.title}",
            metadata={"old_course": old_course_name, "new_course": new_course.title},
        )

    if req.source is not None and req.source != lead.source:
        changes["source"] = {"old": lead.source, "new": req.source}
        lead.source = req.source

    if req.source_details is not None and req.source_details != lead.source_details:
        changes["source_details"] = {"old": lead.source_details, "new": req.source_details}
        lead.source_details = req.source_details

    if req.message is not None and req.message != lead.message:
        changes["message"] = {"old": lead.message, "new": req.message}
        lead.message = req.message

    if req.preferred_contact_time is not None and req.preferred_contact_time != lead.preferred_contact_time:
        changes["preferred_contact_time"] = {
            "old": lead.preferred_contact_time,
            "new": req.preferred_contact_time,
        }
        lead.preferred_contact_time = req.preferred_contact_time

    if req.status is not None and req.status != lead.status:
        _apply_status_transition(
            db, lead=lead, new_status=req.status, reason=req.lost_reason, user=user
        )

    if changes:
        changed_fields = ", ".join(changes.keys())
        record_activity(
            db,
            lead_id=lead.id,
            user_id=user.id,
            activity_type="lead_updated",
            summary=f"Lead details updated ({changed_fields})",
            metadata={"changes": changes},
        )

    lead.updated_at = utc_now()
    db.commit()
    return get_lead_detail(db, lead.id)


def change_lead_status(
    db: Session, lead_id: int, req: LeadStatusChangeRequest, user: User
) -> LeadDetailResponse:
    """Dedicated status change operation preserving full history."""
    lead = db.get(Lead, lead_id)
    if not lead:
        raise NotFoundError("Lead not found.", error_code="LEAD_NOT_FOUND")
    if lead.is_archived:
        raise ConflictError("Cannot change status of an archived lead. Restore it first.")

    _apply_status_transition(db, lead=lead, new_status=req.status, reason=req.reason, user=user)
    lead.updated_at = utc_now()
    db.commit()
    return get_lead_detail(db, lead.id)


def archive_lead(
    db: Session, lead_id: int, req: LeadArchiveRequest, user: User
) -> LeadDetailResponse:
    """Archive a lead without deleting historical admissions, activities, or follow-ups."""
    lead = db.get(Lead, lead_id)
    if not lead:
        raise NotFoundError("Lead not found.", error_code="LEAD_NOT_FOUND")
    if lead.is_archived:
        raise ConflictError("Lead is already archived.")

    now = utc_now()
    lead.is_archived = True
    lead.archived_at = now
    lead.archived_reason = req.reason or "Archived by staff"
    lead.updated_at = now

    record_activity(
        db,
        lead_id=lead.id,
        user_id=user.id,
        activity_type="lead_archived",
        summary="Lead archived",
        body=lead.archived_reason,
    )
    db.commit()
    return get_lead_detail(db, lead.id)


def restore_lead(db: Session, lead_id: int, user: User) -> LeadDetailResponse:
    """Restore an archived lead back to active lists."""
    lead = db.get(Lead, lead_id)
    if not lead:
        raise NotFoundError("Lead not found.", error_code="LEAD_NOT_FOUND")
    if not lead.is_archived:
        raise ConflictError("Lead is already active.")

    now = utc_now()
    lead.is_archived = False
    lead.archived_at = None
    lead.archived_reason = None
    lead.updated_at = now

    record_activity(
        db,
        lead_id=lead.id,
        user_id=user.id,
        activity_type="lead_restored",
        summary="Lead restored from archive",
    )
    db.commit()
    return get_lead_detail(db, lead.id)


def resolve_duplicate_lead(
    db: Session, lead_id: int, req: LeadDuplicateResolveRequest, user: User
) -> LeadDetailResponse:
    """Resolve a flagged potential duplicate either as separate or merged into existing lead."""
    lead = db.get(Lead, lead_id)
    if not lead:
        raise NotFoundError("Lead not found.", error_code="LEAD_NOT_FOUND")
    if not lead.potential_duplicate_of_id:
        raise ValidationError("This lead is not flagged as a potential duplicate.")

    target = db.get(Lead, lead.potential_duplicate_of_id)
    if not target:
        lead.duplicate_resolution_status = "separate"
        lead.potential_duplicate_of_id = None
        db.commit()
        return get_lead_detail(db, lead.id)

    now = utc_now()
    if req.decision == "keep_separate":
        lead.duplicate_resolution_status = "separate"
        lead.updated_at = now
        record_activity(
            db,
            lead_id=lead.id,
            user_id=user.id,
            activity_type="enquiry_linked",
            summary=f"Confirmed as separate person from Lead #{target.id} ({target.full_name})",
            body=req.notes,
        )
        db.commit()
        return get_lead_detail(db, lead.id)

    # associate_existing: guard against merging an enrolled lead
    existing_adm = db.execute(
        select(Admission).where(Admission.lead_id == lead.id)
    ).scalar_one_or_none()
    if existing_adm:
        raise ConflictError("Cannot merge a lead that already has an admission record.")

    # Move enquiry submission references and record link on target lead
    subs = db.execute(
        select(EnquirySubmission).where(EnquirySubmission.lead_id == lead.id)
    ).scalars().all()
    for s in subs:
        s.lead_id = target.id
        s.status = "associated"

    if not target.email and lead.email:
        target.email = lead.email
        target.email_normalized = lead.email_normalized

    record_activity(
        db,
        lead_id=target.id,
        user_id=user.id,
        activity_type="enquiry_linked",
        summary=f"Associated duplicate enquiry from Lead #{lead.id} ({lead.course_name_snapshot})",
        body=req.notes or lead.message,
        metadata={"merged_lead_id": lead.id, "course": lead.course_name_snapshot},
    )
    target.updated_at = now

    lead.is_archived = True
    lead.archived_at = now
    lead.archived_reason = f"Merged with existing Lead #{target.id}"
    lead.duplicate_resolution_status = "merged"
    lead.updated_at = now
    close_pending_followups_for_lead(
        db,
        lead_id=lead.id,
        user_id=user.id,
        reason=f"Closed automatically after merging into Lead #{target.id}",
    )
    record_activity(
        db,
        lead_id=lead.id,
        user_id=user.id,
        activity_type="lead_archived",
        summary=f"Merged into Lead #{target.id} ({target.full_name})",
        body=req.notes,
    )
    db.commit()
    return get_lead_detail(db, target.id)

