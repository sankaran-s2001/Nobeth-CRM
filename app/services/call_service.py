"""Manual call logging service with idempotency protection and optional follow-up scheduling."""

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.database.models import Activity, FollowUp, Lead, User
from app.exceptions import ConflictError, NotFoundError, ValidationError
from app.schemas.activity import ActivityResponse, CallCreateRequest
from app.services.activity_service import record_activity, serialize_activity
from app.utils.datetime_utils import (
    format_local_datetime,
    parse_iso_to_utc,
    parse_local_datetime_input,
    utc_now,
)
from app.utils.validators import validate_and_normalize_phone


def log_manual_call(
    db: Session, lead_id: int, req: CallCreateRequest, user: User
) -> ActivityResponse:
    """
    Record the real outcome of a manually placed phone call.
    Never automatically claims a call succeeded merely because a tel: link was clicked.
    """
    lead = db.get(Lead, lead_id)
    if not lead:
        raise NotFoundError("Lead not found.", error_code="LEAD_NOT_FOUND")
    if lead.is_archived:
        raise ConflictError("Cannot log a call on an archived lead. Restore the lead first.", error_code="LEAD_ARCHIVED")

    # Validate lead has a valid phone before logging call
    try:
        validate_and_normalize_phone(lead.phone)
    except ValueError as exc:
        raise ValidationError(f"Lead phone number is invalid: {exc}", error_code="INVALID_PHONE") from exc

    if req.idempotency_key:
        existing = db.execute(
            select(Activity)
            .options(joinedload(Activity.user))
            .where(Activity.idempotency_key == req.idempotency_key)
        ).scalar_one_or_none()
        if existing and existing.lead_id == lead_id:
            return serialize_activity(existing)

    tz = get_settings().timezone
    now = utc_now()
    if req.called_at:
        try:
            called_at_utc = parse_iso_to_utc(req.called_at, default_tz_name=tz)
        except ValueError as exc:
            raise ValidationError(f"Invalid call date/time: {exc}") from exc
    else:
        called_at_utc = now

    activity = record_activity(
        db,
        lead_id=lead.id,
        user_id=user.id,
        activity_type="call_logged",
        summary=f"Call logged: {req.outcome}",
        body=req.notes,
        metadata={
            "outcome": req.outcome,
            "called_at_utc": called_at_utc.isoformat(),
            "called_at_display": format_local_datetime(called_at_utc, tz),
            "phone_called": lead.phone_normalized,
        },
        idempotency_key=req.idempotency_key,
    )

    # First communication transitions New -> Contacted cleanly while preserving history
    if lead.status == "New":
        lead.status = "Contacted"
        record_activity(
            db,
            lead_id=lead.id,
            user_id=user.id,
            activity_type="status_changed",
            summary="Status changed: New -> Contacted",
            metadata={
                "old_status": "New",
                "new_status": "Contacted",
                "reason": f"Initial call logged ({req.outcome})",
            },
        )

    if req.next_followup_date and lead.status not in ("Enrolled", "Lost"):
        try:
            due_at_utc = parse_local_datetime_input(
                req.next_followup_date, req.next_followup_time or "10:30", tz_name=tz
            )
        except ValueError as exc:
            raise ValidationError(f"Invalid follow-up date/time: {exc}") from exc

        fu_title = req.next_followup_title or f"Follow-up after call ({req.outcome})"
        fu = FollowUp(
            lead_id=lead.id,
            created_by_id=user.id,
            title=fu_title,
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
            summary=f"Follow-up scheduled: {fu_title}",
            metadata={
                "followup_id": fu.id,
                "due_at_utc": due_at_utc.isoformat(),
                "due_display": format_local_datetime(due_at_utc, tz),
            },
        )

    lead.updated_at = now
    db.commit()
    db.refresh(activity)
    return serialize_activity(activity, tz_name=tz)

