"""Reports API routes."""

from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.database.models import User
from app.dependencies import require_staff_user
from app.schemas.report import CourseBreakdownItem, ReportSummaryResponse, SourceBreakdownItem
from app.services.report_service import generate_report

router = APIRouter(prefix="/api/reports", tags=["Reports"])


@router.get("/summary", response_model=ReportSummaryResponse)
def get_reports_summary(
    period: str = Query(default="all_time"),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    _user: User = Depends(require_staff_user),
    db: Session = Depends(get_db),
):
    """Full cohort-accurate report summary including status, course, and source breakdowns."""
    return generate_report(db, period=period, start_date_str=start_date, end_date_str=end_date)


@router.get("/sources", response_model=List[SourceBreakdownItem])
def get_reports_sources(
    period: str = Query(default="all_time"),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    _user: User = Depends(require_staff_user),
    db: Session = Depends(get_db),
):
    """Lead source breakdown for the selected period."""
    return generate_report(
        db, period=period, start_date_str=start_date, end_date_str=end_date
    ).by_source


@router.get("/courses", response_model=List[CourseBreakdownItem])
def get_reports_courses(
    period: str = Query(default="all_time"),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    _user: User = Depends(require_staff_user),
    db: Session = Depends(get_db),
):
    """Course-wise lead breakdown for the selected period."""
    return generate_report(
        db, period=period, start_date_str=start_date, end_date_str=end_date
    ).by_course

