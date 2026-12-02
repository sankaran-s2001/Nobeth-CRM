"""Admissions management and LMS handoff API routes."""

from typing import Optional
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.database import get_db
from app.database.models import User
from app.dependencies import require_csrf_protected_user, require_staff_user
from app.schemas.admission import (
    AdmissionResponse,
    AdmissionUpdateRequest,
    LmsManualConfirmRequest,
)
from app.services.admission_service import get_admission_detail, list_admissions, update_admission
from app.services.lms_service import (
    confirm_manual_lms_handoff,
    export_admission_for_lms,
    sync_admission_to_lms_api,
)

router = APIRouter(prefix="/api/admissions", tags=["Admissions"])


@router.get("")
def get_admissions(
    search: Optional[str] = Query(default=None, max_length=120),
    course_id: Optional[int] = Query(default=None, ge=1),
    lms_status: Optional[str] = Query(default=None, max_length=40),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=0, ge=0, le=100),
    _user: User = Depends(require_staff_user),
    db: Session = Depends(get_db),
):
    """List confirmed enrolled student admissions."""
    settings = get_settings()
    size = page_size if page_size > 0 else settings.default_page_size
    items, meta = list_admissions(
        db, search=search, course_id=course_id, lms_status=lms_status, page=page, page_size=size
    )
    return {"items": items, "pagination": meta, "lms_api_enabled": settings.lms_integration_enabled}


@router.get("/{admission_id}", response_model=AdmissionResponse)
def get_admission(
    admission_id: int,
    _user: User = Depends(require_staff_user),
    db: Session = Depends(get_db),
):
    """Fetch single admission record with LMS handoff logs."""
    return get_admission_detail(db, admission_id)


@router.patch("/{admission_id}", response_model=AdmissionResponse)
def patch_admission(
    admission_id: int,
    payload: AdmissionUpdateRequest,
    current_user: User = Depends(require_csrf_protected_user),
    db: Session = Depends(get_db),
):
    """Update admission notes or admission date."""
    return update_admission(db, admission_id, payload, current_user)


@router.post("/{admission_id}/lms-export")
def post_lms_export(
    admission_id: int,
    format: str = Query(default="csv", pattern="^(csv|json)$"),
    current_user: User = Depends(require_csrf_protected_user),
    db: Session = Depends(get_db),
):
    """Export enrolled student data as CSV or JSON for manual LMS transfer."""
    filename, media_type, content = export_admission_for_lms(db, admission_id, format, current_user)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/{admission_id}/lms-sync", response_model=AdmissionResponse)
def post_lms_sync(
    admission_id: int,
    current_user: User = Depends(require_csrf_protected_user),
    db: Session = Depends(get_db),
):
    """Synchronize admission to Nobeth LMS when LMS_INTEGRATION_ENABLED=true."""
    return sync_admission_to_lms_api(db, admission_id, current_user)


@router.post("/{admission_id}/lms-manual-confirmation", response_model=AdmissionResponse)
def post_lms_manual_confirmation(
    admission_id: int,
    payload: LmsManualConfirmRequest,
    current_user: User = Depends(require_csrf_protected_user),
    db: Session = Depends(get_db),
):
    """Confirm manual creation of the student account in Nobeth LMS."""
    return confirm_manual_lms_handoff(db, admission_id, payload, current_user)

