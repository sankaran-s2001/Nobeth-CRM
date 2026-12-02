"""Activity timeline and notes management service."""

import json
from typing import Any, Dict, List, Optional
from sqlalchemy import asc, desc, select
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.database.models import Activity, Lead, User
from app.exceptions import ConflictError, NotFoundError, ValidationError
from app.schemas.activity import ActivityResponse, NoteCreateRequest, NoteUpdateRequest
from app.utils.datetime_utils import format_local_datetime, utc_now


def record_activity(
    db: Session,
    *,
    lead_id: int,
    user_id: Optional[int],
    activity_type: str,
    summary: str,
    body: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    idempotency_key: Optional[str] = None,
) -> Activity:
    """Create an Activity ORM record inside the caller's active database transaction."""
    activity = Activity(
        lead_id=lead_id,
        user_id=user_id,
        activity_type=activity_type,
        summary=summary,
        body=body,
        metadata_json=json.dumps(metadata, ensure_ascii=False) if metadata is not None else None,
        idempotency_key=idempotency_key,
        created_at=utc_now(),
    )
    db.add(activity)
    return activity


def serialize_activity(activity: Activity, tz_name: Optional[str] = None) -> ActivityResponse:
    """Convert an Activity ORM row into ActivityResponse."""
    tz = tz_name or get_settings().timezone
    meta = None
    if activity.metadata_json:
        try:
            meta = json.loads(activity.metadata_json)
        except json.JSONDecodeError:
            meta = None

    staff_name = activity.user.full_name if activity.user else None
    return ActivityResponse(
        id=activity.id,
        lead_id=activity.lead_id,
        user_id=activity.user_id,
        staff_name=staff_name or ("Website Enquiry" if activity.activity_type == "lead_created" else "System"),
        activity_type=activity.activity_type,
        summary=activity.summary,
        body=activity.body,
        metadata=meta,
        edited_at=activity.edited_at,
        edited_at_display=format_local_datetime(activity.edited_at, tz) if activity.edited_at else None,
        created_at=activity.created_at,
        created_at_display=format_local_datetime(activity.created_at, tz) or "",
    )


def list_lead_activities(
    db: Session,
    lead_id: int,
    *,
    order: str = "desc",
    activity_type: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> List[ActivityResponse]:
    """Retrieve chronological activities for a lead."""
    lead = db.get(Lead, lead_id)
    if not lead:
        raise NotFoundError("Lead not found.", error_code="LEAD_NOT_FOUND")

    stmt = (
        select(Activity)
        .options(joinedload(Activity.user))
        .where(Activity.lead_id == lead_id)
    )
    if activity_type:
        if activity_type == "notes":
            stmt = stmt.where(Activity.activity_type.in_(["note_added", "note_edited"]))
        else:
            stmt = stmt.where(Activity.activity_type == activity_type)

    sort_col = asc(Activity.created_at) if order.lower() == "asc" else desc(Activity.created_at)
    sort_id = asc(Activity.id) if order.lower() == "asc" else desc(Activity.id)
    stmt = stmt.order_by(sort_col, sort_id).offset(max(0, offset)).limit(max(1, min(200, limit)))

    rows = db.execute(stmt).scalars().all()
    tz = get_settings().timezone
    return [serialize_activity(row, tz) for row in rows]


def add_note(db: Session, lead_id: int, req: NoteCreateRequest, user: User) -> ActivityResponse:
    """Persist a staff note on a lead with optional idempotency protection."""
    lead = db.get(Lead, lead_id)
    if not lead:
        raise NotFoundError("Lead not found.", error_code="LEAD_NOT_FOUND")
    if lead.is_archived:
        raise ConflictError("Cannot add notes to an archived lead. Restore the lead first.", error_code="LEAD_ARCHIVED")

    if req.idempotency_key:
        existing = db.execute(
            select(Activity)
            .options(joinedload(Activity.user))
            .where(Activity.idempotency_key == req.idempotency_key)
        ).scalar_one_or_none()
        if existing and existing.lead_id == lead_id:
            return serialize_activity(existing)

    activity = record_activity(
        db,
        lead_id=lead_id,
        user_id=user.id,
        activity_type="note_added",
        summary="Note added",
        body=req.body,
        idempotency_key=req.idempotency_key,
    )
    lead.updated_at = utc_now()
    db.commit()
    db.refresh(activity)
    return serialize_activity(activity)


def edit_note(db: Session, activity_id: int, req: NoteUpdateRequest, user: User) -> ActivityResponse:
    """Edit an existing note while preserving its previous content in metadata edit history."""
    activity = db.execute(
        select(Activity).options(joinedload(Activity.user)).where(Activity.id == activity_id)
    ).scalar_one_or_none()
    if not activity:
        raise NotFoundError("Activity record not found.", error_code="ACTIVITY_NOT_FOUND")
    if activity.activity_type not in ("note_added", "note_edited"):
        raise ValidationError("Only notes can be edited.")

    lead = db.get(Lead, activity.lead_id)
    if not lead:
        raise NotFoundError("Lead not found.", error_code="LEAD_NOT_FOUND")
    if lead.is_archived:
        raise ConflictError("Cannot edit notes on an archived lead.", error_code="LEAD_ARCHIVED")

    meta: Dict[str, Any] = {}
    if activity.metadata_json:
        try:
            meta = json.loads(activity.metadata_json)
        except json.JSONDecodeError:
            meta = {}

    history = list(meta.get("edit_history", []))
    now = utc_now()
    history.append(
        {
            "previous_body": activity.body,
            "edited_by": user.full_name,
            "edited_at": now.isoformat(),
            "reason": req.edit_reason,
        }
    )
    meta["edit_history"] = history

    activity.body = req.body
    activity.edited_at = now
    activity.summary = "Note updated"
    activity.metadata_json = json.dumps(meta, ensure_ascii=False)
    lead.updated_at = now

    record_activity(
        db,
        lead_id=lead.id,
        user_id=user.id,
        activity_type="note_edited",
        summary=f"Edited note #{activity.id}",
        body=req.edit_reason,
        metadata={"note_activity_id": activity.id},
    )

    db.commit()
    db.refresh(activity)
    return serialize_activity(activity)

