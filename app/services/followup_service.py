"""Follow-up task scheduling, due/overdue reminder calculations, and lifecycle management."""

from datetime import datetime
from typing import Dict, List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.database.models import FollowUp, Lead, User
from app.exceptions import ConflictError, NotFoundError, ValidationError
from app.schemas.followup import (
    FollowUpCancelRequest,
    FollowUpCreateRequest,
    FollowUpResponse,
    FollowUpUpdateRequest,
)
from app.services.activity_service import record_activity
from app.utils.datetime_utils import (
    classify_followup_bucket,
    format_local_datetime,
    local_day_bounds_utc,
    parse_local_datetime_input,
    to_local_datetime,
    utc_now,
)


def serialize_followup(
    fu: FollowUp,
    *,
    tz_name: Optional[str] = None,
    now_utc: Optional[datetime] = None,
) -> FollowUpResponse:
    """Serialize a FollowUp ORM object with timezone-accurate bucket and overdue flags."""
    tz = tz_name or get_settings().timezone
    ref_now = now_utc or utc_now()
    bucket = classify_followup_bucket(fu.due_at, fu.status, tz_name=tz, now_utc=ref_now)
    local_due = to_local_datetime(fu.due_at, tz)
    lead = fu.lead

    return FollowUpResponse(
        id=fu.id,
        lead_id=fu.lead_id,
        lead_name=lead.full_name if lead else f"Lead #{fu.lead_id}",
        lead_phone=lead.phone if lead else "",
        lead_status=lead.status if lead else "",
        lead_is_archived=bool(lead.is_archived) if lead else False,
        course_title=lead.course_name_snapshot if lead else "",
        title=fu.title,
        notes=fu.notes,
        due_at=fu.due_at,
        due_date_local=local_due.strftime("%Y-%m-%d") if local_due else "",
        due_time_local=local_due.strftime("%H:%M") if local_due else "",
        due_at_display=format_local_datetime(fu.due_at, tz) or "",
        status=fu.status,
        bucket=bucket,
        is_overdue=(bucket == "overdue"),
        completed_at_display=format_local_datetime(fu.completed_at, tz) if fu.completed_at else None,
        cancelled_at_display=format_local_datetime(fu.cancelled_at, tz) if fu.cancelled_at else None,
        cancellation_reason=fu.cancellation_reason,
        created_at_display=format_local_datetime(fu.created_at, tz) or "",
    )


def count_due_followups(db: Session, *, now_utc: Optional[datetime] = None) -> int:
    """Count pending follow-ups on active leads that are overdue or due today in configured timezone."""
    settings = get_settings()
    ref_now = now_utc or utc_now()
    _, end_of_today_utc = local_day_bounds_utc(tz_name=settings.timezone, now_utc=ref_now)

    return db.execute(
        select(func.count(FollowUp.id))
        .join(Lead, FollowUp.lead_id == Lead.id)
        .where(
            FollowUp.status == "Pending",
            FollowUp.due_at < end_of_today_utc,
            Lead.is_archived.is_(False),
        )
    ).scalar_one()


def create_followup(db: Session, req: FollowUpCreateRequest, user: User) -> FollowUpResponse:
    """Schedule a follow-up for an active non-terminal lead."""
    lead = db.get(Lead, req.lead_id)
    if not lead:
        raise NotFoundError("Lead not found.", error_code="LEAD_NOT_FOUND")
    if lead.is_archived:
        raise ConflictError("Cannot schedule follow-ups for an archived lead. Restore it first.")
    if lead.status == "Enrolled":
        raise ConflictError("Enrolled leads do not accept new counselling follow-ups.")
    if lead.status == "Lost":
        raise ConflictError("Reopen a Lost lead before scheduling a new follow-up.")

    tz = get_settings().timezone
    try:
        due_at_utc = parse_local_datetime_input(req.due_date, req.due_time, tz_name=tz)
    except ValueError as exc:
        raise ValidationError(f"Invalid follow-up date or time: {exc}") from exc

    now = utc_now()
    fu = FollowUp(
        lead_id=lead.id,
        created_by_id=user.id,
        title=req.title,
        notes=req.notes,
        due_at=due_at_utc,
        status="Pending",
        created_at=now,
        updated_at=now,
    )
    db.add(fu)
    db.flush()

    record_activity(
        db,
        lead_id=lead.id,
        user_id=user.id,
        activity_type="followup_created",
        summary=f"Follow-up scheduled: {req.title}",
        body=req.notes,
        metadata={
            "followup_id": fu.id,
            "due_at_utc": due_at_utc.isoformat(),
            "due_display": format_local_datetime(due_at_utc, tz),
        },
    )
    lead.updated_at = now
    db.commit()
    db.refresh(fu)
    fu.lead = lead
    return serialize_followup(fu, tz_name=tz, now_utc=now)


def list_followups(
    db: Session,
    *,
    bucket: Optional[str] = None,
    lead_id: Optional[int] = None,
    include_archived: bool = False,
    now_utc: Optional[datetime] = None,
) -> Tuple[List[FollowUpResponse], Dict[str, int]]:
    """List follow-ups filtered by bucket ('overdue', 'due_today', 'upcoming', 'completed', 'cancelled')."""
    settings = get_settings()
    ref_now = now_utc or utc_now()

    stmt = select(FollowUp).options(joinedload(FollowUp.lead)).join(Lead, FollowUp.lead_id == Lead.id)
    if lead_id is not None:
        stmt = stmt.where(FollowUp.lead_id == lead_id)
    if not include_archived:
        stmt = stmt.where(Lead.is_archived.is_(False))

    stmt = stmt.order_by(FollowUp.due_at.asc(), FollowUp.id.asc())
    rows = db.execute(stmt).scalars().all()

    counts: Dict[str, int] = {
        "overdue": 0,
        "due_today": 0,
        "upcoming": 0,
        "completed": 0,
        "cancelled": 0,
        "due_total": 0,
    }
    items: List[FollowUpResponse] = []
    for row in rows:
        item = serialize_followup(row, tz_name=settings.timezone, now_utc=ref_now)
        counts[item.bucket] = counts.get(item.bucket, 0) + 1
        if bucket in (None, "", "all"):
            items.append(item)
        elif bucket == "due" and item.bucket in ("overdue", "due_today"):
            items.append(item)
        elif item.bucket == bucket:
            items.append(item)

    counts["due_total"] = counts["overdue"] + counts["due_today"]
    return items, counts


def update_followup(
    db: Session, followup_id: int, req: FollowUpUpdateRequest, user: User
) -> FollowUpResponse:
    """Reschedule or edit a pending follow-up."""
    fu = db.execute(
        select(FollowUp).options(joinedload(FollowUp.lead)).where(FollowUp.id == followup_id)
    ).scalar_one_or_none()
    if not fu:
        raise NotFoundError("Follow-up not found.", error_code="FOLLOWUP_NOT_FOUND")
    if fu.status != "Pending":
        raise ConflictError(f"Cannot modify a follow-up that is already {fu.status}.")
    if fu.lead and fu.lead.is_archived:
        raise ConflictError("Cannot update follow-up on an archived lead.")

    tz = get_settings().timezone
    old_due_display = format_local_datetime(fu.due_at, tz)
    rescheduled = False

    if req.due_date is not None or req.due_time is not None:
        local_curr = to_local_datetime(fu.due_at, tz)
        target_date = req.due_date or local_curr.strftime("%Y-%m-%d")
        target_time = req.due_time or local_curr.strftime("%H:%M")
        try:
            new_due = parse_local_datetime_input(target_date, target_time, tz_name=tz)
        except ValueError as exc:
            raise ValidationError(f"Invalid date or time: {exc}") from exc
        if new_due != fu.due_at:
            fu.due_at = new_due
            rescheduled = True

    if req.title is not None:
        fu.title = req.title
    if req.notes is not None:
        fu.notes = req.notes

    now = utc_now()
    fu.updated_at = now

    new_due_display = format_local_datetime(fu.due_at, tz)
    record_activity(
        db,
        lead_id=fu.lead_id,
        user_id=user.id,
        activity_type="followup_rescheduled" if rescheduled else "followup_updated",
        summary=(
            f"Follow-up rescheduled to {new_due_display}"
            if rescheduled
            else f"Follow-up updated: {fu.title}"
        ),
        body=fu.notes,
        metadata={
            "followup_id": fu.id,
            "previous_due": old_due_display,
            "new_due": new_due_display,
        },
    )
    if fu.lead:
        fu.lead.updated_at = now
    db.commit()
    db.refresh(fu)
    return serialize_followup(fu, tz_name=tz, now_utc=now)


def complete_followup(db: Session, followup_id: int, user: User) -> FollowUpResponse:
    """Mark a pending follow-up as completed, preventing duplicate completion."""
    fu = db.execute(
        select(FollowUp).options(joinedload(FollowUp.lead)).where(FollowUp.id == followup_id)
    ).scalar_one_or_none()
    if not fu:
        raise NotFoundError("Follow-up not found.", error_code="FOLLOWUP_NOT_FOUND")
    if fu.status == "Completed":
        raise ConflictError("Follow-up has already been completed.", error_code="ALREADY_COMPLETED")
    if fu.status == "Cancelled":
        raise ConflictError("Cancelled follow-ups cannot be completed.", error_code="ALREADY_CANCELLED")

    now = utc_now()
    fu.status = "Completed"
    fu.completed_at = now
    fu.updated_at = now

    record_activity(
        db,
        lead_id=fu.lead_id,
        user_id=user.id,
        activity_type="followup_completed",
        summary=f"Follow-up completed: {fu.title}",
        metadata={"followup_id": fu.id},
    )
    if fu.lead:
        fu.lead.updated_at = now
    db.commit()
    db.refresh(fu)
    return serialize_followup(fu, now_utc=now)


def cancel_followup(
    db: Session, followup_id: int, req: FollowUpCancelRequest, user: User
) -> FollowUpResponse:
    """Cancel a pending follow-up with a recorded reason."""
    fu = db.execute(
        select(FollowUp).options(joinedload(FollowUp.lead)).where(FollowUp.id == followup_id)
    ).scalar_one_or_none()
    if not fu:
        raise NotFoundError("Follow-up not found.", error_code="FOLLOWUP_NOT_FOUND")
    if fu.status != "Pending":
        raise ConflictError(f"Cannot cancel a follow-up that is already {fu.status}.")

    now = utc_now()
    fu.status = "Cancelled"
    fu.cancelled_at = now
    fu.cancellation_reason = req.reason
    fu.updated_at = now

    record_activity(
        db,
        lead_id=fu.lead_id,
        user_id=user.id,
        activity_type="followup_cancelled",
        summary=f"Follow-up cancelled: {fu.title}",
        body=req.reason,
        metadata={"followup_id": fu.id, "reason": req.reason},
    )
    if fu.lead:
        fu.lead.updated_at = now
    db.commit()
    db.refresh(fu)
    return serialize_followup(fu, now_utc=now)


def close_pending_followups_for_lead(
    db: Session, *, lead_id: int, user_id: Optional[int], reason: str
) -> int:
    """Close all pending follow-ups inside the caller's transaction when a lead becomes Enrolled or Lost."""
    pending = db.execute(
        select(FollowUp).where(FollowUp.lead_id == lead_id, FollowUp.status == "Pending")
    ).scalars().all()
    if not pending:
        return 0

    now = utc_now()
    for fu in pending:
        fu.status = "Cancelled"
        fu.cancelled_at = now
        fu.cancellation_reason = reason
        fu.updated_at = now
        record_activity(
            db,
            lead_id=lead_id,
            user_id=user_id,
            activity_type="followup_cancelled",
            summary=f"Follow-up auto-closed: {fu.title}",
            body=reason,
            metadata={"followup_id": fu.id, "reason": reason, "auto_closed": True},
        )
    return len(pending)

