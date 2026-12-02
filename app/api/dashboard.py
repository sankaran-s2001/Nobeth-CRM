"""Dashboard summary and recent leads API routes."""

from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.database import get_db
from app.database.models import User
from app.dependencies import require_staff_user
from app.services.lead_service import list_leads
from app.services.report_service import get_dashboard_summary
from app.utils.datetime_utils import greeting_for_hour

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/summary")
def dashboard_summary(
    _user: User = Depends(require_staff_user),
    db: Session = Depends(get_db),
):
    """Return real database counts for the four dashboard summary cards."""
    settings = get_settings()
    metrics = get_dashboard_summary(db)
    metrics["greeting"] = greeting_for_hour(settings.timezone)
    return metrics


@router.get("/recent-leads")
def dashboard_recent_leads(
    search: Optional[str] = Query(default=None, max_length=120),
    status: Optional[str] = Query(default=None, max_length=30),
    course_id: Optional[int] = Query(default=None, ge=1),
    source: Optional[str] = Query(default=None, max_length=40),
    followup_state: Optional[str] = Query(default=None, max_length=30),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=8, ge=1, le=50),
    _user: User = Depends(require_staff_user),
    db: Session = Depends(get_db),
):
    """Paginated recent leads table for the dashboard."""
    items, meta = list_leads(
        db,
        search=search,
        status=status,
        course_id=course_id,
        source=source,
        followup_state=followup_state,
        archived_mode="active",
        page=page,
        page_size=page_size,
    )
    return {"items": items, "pagination": meta}

