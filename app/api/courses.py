"""Course management API routes."""

from typing import List
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.database.models import User
from app.dependencies import require_csrf_protected_user, require_staff_user
from app.schemas.course import CourseCreateRequest, CourseResponse, CourseUpdateRequest
from app.services.course_service import create_course, list_courses, update_course

router = APIRouter(prefix="/api/courses", tags=["Courses"])


@router.get("", response_model=List[CourseResponse])
def get_courses(
    include_inactive: bool = Query(default=True),
    _user: User = Depends(require_staff_user),
    db: Session = Depends(get_db),
):
    """List courses for CRM staff."""
    return list_courses(db, include_inactive=include_inactive)


@router.post("", response_model=CourseResponse, status_code=status.HTTP_201_CREATED)
def post_course(
    payload: CourseCreateRequest,
    _user: User = Depends(require_csrf_protected_user),
    db: Session = Depends(get_db),
):
    """Create a new course."""
    return create_course(db, payload)


@router.patch("/{course_id}", response_model=CourseResponse)
def patch_course(
    course_id: int,
    payload: CourseUpdateRequest,
    _user: User = Depends(require_csrf_protected_user),
    db: Session = Depends(get_db),
):
    """Update course metadata or active status."""
    return update_course(db, course_id, payload)

