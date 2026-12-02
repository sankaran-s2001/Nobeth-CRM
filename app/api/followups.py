"""Follow-up task API routes."""

from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.database.models import User
from app.dependencies import require_csrf_protected_user, require_staff_user
from app.schemas.followup import (
    FollowUpCancelRequest,
    FollowUpCreateRequest,
    FollowUpResponse,
    FollowUpUpdateRequest,
)
from app.services.followup_service import (
    cancel_followup,
    complete_followup,
    create_followup,
    list_followups,
    update_followup,
)

router = APIRouter(prefix="/api/follow-ups", tags=["Follow-ups"])


@router.get("")
def get_followups(
    bucket: Optional[str] = Query(
        default=None, pattern="^(all|due|overdue|due_today|upcoming|completed|cancelled)$"
    ),
    lead_id: Optional[int] = Query(default=None, ge=1),
    include_archived: bool = Query(default=False),
    _user: User = Depends(require_staff_user),
    db: Session = Depends(get_db),
):
    """List follow-ups grouped by overdue/due_today/upcoming/completed with bucket counts."""
    items, counts = list_followups(
        db, bucket=bucket, lead_id=lead_id, include_archived=include_archived
    )
    return {"items": items, "counts": counts}


@router.post("", response_model=FollowUpResponse, status_code=status.HTTP_201_CREATED)
def post_followup(
    payload: FollowUpCreateRequest,
    current_user: User = Depends(require_csrf_protected_user),
    db: Session = Depends(get_db),
):
    """Schedule a new follow-up."""
    return create_followup(db, payload, current_user)


@router.patch("/{followup_id}", response_model=FollowUpResponse)
def patch_followup(
    followup_id: int,
    payload: FollowUpUpdateRequest,
    current_user: User = Depends(require_csrf_protected_user),
    db: Session = Depends(get_db),
):
    """Reschedule or update a pending follow-up."""
    return update_followup(db, followup_id, payload, current_user)


@router.post("/{followup_id}/complete", response_model=FollowUpResponse)
def post_complete_followup(
    followup_id: int,
    current_user: User = Depends(require_csrf_protected_user),
    db: Session = Depends(get_db),
):
    """Mark a follow-up as completed."""
    return complete_followup(db, followup_id, current_user)


@router.post("/{followup_id}/cancel", response_model=FollowUpResponse)
def post_cancel_followup(
    followup_id: int,
    payload: FollowUpCancelRequest,
    current_user: User = Depends(require_csrf_protected_user),
    db: Session = Depends(get_db),
):
    """Cancel a pending follow-up with reason."""
    return cancel_followup(db, followup_id, payload, current_user)

