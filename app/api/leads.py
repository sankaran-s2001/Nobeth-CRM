"""Lead management, notes, manual calls, and activity timeline API routes."""

from datetime import date
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.database import get_db
from app.database.models import User
from app.dependencies import require_csrf_protected_user, require_staff_user
from app.schemas.activity import (
    ActivityResponse,
    CallCreateRequest,
    NoteCreateRequest,
    NoteUpdateRequest,
)
from app.schemas.admission import AdmissionConvertRequest, AdmissionResponse
from app.schemas.lead import (
    LeadArchiveRequest,
    LeadCreateRequest,
    LeadDetailResponse,
    LeadDuplicateResolveRequest,
    LeadStatusChangeRequest,
    LeadUpdateRequest,
)
from app.services.activity_service import add_note, edit_note, list_lead_activities
from app.services.admission_service import convert_lead_to_admission
from app.services.call_service import log_manual_call
from app.services.lead_service import (
    archive_lead,
    change_lead_status,
    create_lead_manual,
    get_lead_detail,
    list_leads,
    resolve_duplicate_lead,
    restore_lead,
    update_lead,
)

router = APIRouter(prefix="/api", tags=["Leads"])


@router.get("/leads")
def get_leads(
    search: Optional[str] = Query(default=None, max_length=120),
    status_filter: Optional[str] = Query(default=None, alias="status", max_length=30),
    course_id: Optional[int] = Query(default=None, ge=1),
    source: Optional[str] = Query(default=None, max_length=40),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    followup_state: Optional[str] = Query(default=None, max_length=30),
    archived: str = Query(default="active", pattern="^(active|archived|all)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=0, ge=0, le=100),
    _user: User = Depends(require_staff_user),
    db: Session = Depends(get_db),
):
    """Search, filter, and paginate leads."""
    settings = get_settings()
    size = page_size if page_size > 0 else settings.default_page_size
    items, meta = list_leads(
        db,
        search=search,
        status=status_filter,
        course_id=course_id,
        source=source,
        date_from=date_from,
        date_to=date_to,
        followup_state=followup_state,
        archived_mode=archived,
        page=page,
        page_size=size,
    )
    return {"items": items, "pagination": meta}


@router.post("/leads", response_model=LeadDetailResponse, status_code=status.HTTP_201_CREATED)
def post_lead(
    payload: LeadCreateRequest,
    current_user: User = Depends(require_csrf_protected_user),
    db: Session = Depends(get_db),
):
    """Create a lead manually."""
    return create_lead_manual(db, payload, current_user)


@router.get("/leads/{lead_id}", response_model=LeadDetailResponse)
def get_lead(
    lead_id: int,
    _user: User = Depends(require_staff_user),
    db: Session = Depends(get_db),
):
    """Get complete lead details."""
    return get_lead_detail(db, lead_id)


@router.patch("/leads/{lead_id}", response_model=LeadDetailResponse)
def patch_lead(
    lead_id: int,
    payload: LeadUpdateRequest,
    current_user: User = Depends(require_csrf_protected_user),
    db: Session = Depends(get_db),
):
    """Update editable lead fields."""
    return update_lead(db, lead_id, payload, current_user)


@router.post("/leads/{lead_id}/status", response_model=LeadDetailResponse)
def post_lead_status(
    lead_id: int,
    payload: LeadStatusChangeRequest,
    current_user: User = Depends(require_csrf_protected_user),
    db: Session = Depends(get_db),
):
    """Change lead status (requires reason for Lost; blocks direct Enrolled)."""
    return change_lead_status(db, lead_id, payload, current_user)


@router.post("/leads/{lead_id}/archive", response_model=LeadDetailResponse)
def post_archive_lead(
    lead_id: int,
    payload: LeadArchiveRequest = LeadArchiveRequest(),
    current_user: User = Depends(require_csrf_protected_user),
    db: Session = Depends(get_db),
):
    """Archive a lead without deleting historical records."""
    return archive_lead(db, lead_id, payload, current_user)


@router.post("/leads/{lead_id}/restore", response_model=LeadDetailResponse)
def post_restore_lead(
    lead_id: int,
    current_user: User = Depends(require_csrf_protected_user),
    db: Session = Depends(get_db),
):
    """Restore an archived lead."""
    return restore_lead(db, lead_id, current_user)


@router.post("/leads/{lead_id}/resolve-duplicate", response_model=LeadDetailResponse)
def post_resolve_duplicate(
    lead_id: int,
    payload: LeadDuplicateResolveRequest,
    current_user: User = Depends(require_csrf_protected_user),
    db: Session = Depends(get_db),
):
    """Resolve a potential duplicate either as separate or merged with existing lead."""
    return resolve_duplicate_lead(db, lead_id, payload, current_user)


@router.get("/leads/{lead_id}/activities", response_model=List[ActivityResponse])
def get_activities(
    lead_id: int,
    order: str = Query(default="desc", pattern="^(asc|desc)$"),
    activity_type: Optional[str] = Query(default=None, max_length=40),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _user: User = Depends(require_staff_user),
    db: Session = Depends(get_db),
):
    """List chronological notes, calls, and events for a lead."""
    return list_lead_activities(
        db, lead_id, order=order, activity_type=activity_type, limit=limit, offset=offset
    )


@router.post(
    "/leads/{lead_id}/notes", response_model=ActivityResponse, status_code=status.HTTP_201_CREATED
)
def post_note(
    lead_id: int,
    payload: NoteCreateRequest,
    current_user: User = Depends(require_csrf_protected_user),
    db: Session = Depends(get_db),
):
    """Add a note to a lead."""
    return add_note(db, lead_id, payload, current_user)


@router.patch("/activities/{activity_id}", response_model=ActivityResponse)
def patch_note(
    activity_id: int,
    payload: NoteUpdateRequest,
    current_user: User = Depends(require_csrf_protected_user),
    db: Session = Depends(get_db),
):
    """Edit an existing note while recording modification history."""
    return edit_note(db, activity_id, payload, current_user)


@router.post(
    "/leads/{lead_id}/calls", response_model=ActivityResponse, status_code=status.HTTP_201_CREATED
)
def post_call(
    lead_id: int,
    payload: CallCreateRequest,
    current_user: User = Depends(require_csrf_protected_user),
    db: Session = Depends(get_db),
):
    """Log the manual outcome of a phone call."""
    return log_manual_call(db, lead_id, payload, current_user)


@router.post(
    "/leads/{lead_id}/convert", response_model=AdmissionResponse, status_code=status.HTTP_201_CREATED
)
def post_convert_lead(
    lead_id: int,
    payload: AdmissionConvertRequest = AdmissionConvertRequest(),
    current_user: User = Depends(require_csrf_protected_user),
    db: Session = Depends(get_db),
):
    """Convert an eligible lead into a confirmed admission record atomically."""
    return convert_lead_to_admission(db, lead_id, payload, current_user)

