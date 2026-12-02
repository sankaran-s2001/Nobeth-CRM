"""Course management service protecting historical leads and admissions."""

from typing import List
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import Admission, Course, Lead
from app.exceptions import ConflictError, NotFoundError, ValidationError
from app.schemas.course import CourseCreateRequest, CourseResponse, CourseUpdateRequest
from app.utils.datetime_utils import utc_now
from app.utils.validators import slugify


def list_courses(db: Session, *, include_inactive: bool = True) -> List[CourseResponse]:
    """List courses ordered by display_order with lead and admission usage counts."""
    stmt = select(Course)
    if not include_inactive:
        stmt = stmt.where(Course.is_active.is_(True))
    stmt = stmt.order_by(Course.display_order.asc(), Course.id.asc())
    courses = db.execute(stmt).scalars().all()

    if not courses:
        return []

    lead_counts = dict(
        db.execute(select(Lead.course_id, func.count(Lead.id)).group_by(Lead.course_id)).all()
    )
    adm_counts = dict(
        db.execute(select(Admission.course_id, func.count(Admission.id)).group_by(Admission.course_id)).all()
    )

    return [
        CourseResponse(
            id=c.id,
            title=c.title,
            slug=c.slug,
            duration_text=c.duration_text,
            level=c.level,
            description=c.description,
            is_active=c.is_active,
            display_order=c.display_order,
            lead_count=lead_counts.get(c.id, 0),
            admission_count=adm_counts.get(c.id, 0),
            created_at=c.created_at,
            updated_at=c.updated_at,
        )
        for c in courses
    ]


def create_course(db: Session, req: CourseCreateRequest) -> CourseResponse:
    """Create a new course while enforcing unique title and slug."""
    slug = slugify(req.title)
    if not slug:
        raise ValidationError("Course title must contain alphanumeric characters.")

    dup = db.execute(
        select(Course).where((Course.title == req.title) | (Course.slug == slug))
    ).scalar_one_or_none()
    if dup:
        raise ConflictError(f"A course named '{req.title}' already exists.", error_code="COURSE_EXISTS")

    now = utc_now()
    course = Course(
        title=req.title,
        slug=slug,
        duration_text=req.duration_text,
        level=req.level,
        description=req.description,
        is_active=req.is_active,
        display_order=req.display_order,
        created_at=now,
        updated_at=now,
    )
    db.add(course)
    db.commit()
    db.refresh(course)
    return CourseResponse(
        id=course.id,
        title=course.title,
        slug=course.slug,
        duration_text=course.duration_text,
        level=course.level,
        description=course.description,
        is_active=course.is_active,
        display_order=course.display_order,
        lead_count=0,
        admission_count=0,
        created_at=course.created_at,
        updated_at=course.updated_at,
    )


def update_course(db: Session, course_id: int, req: CourseUpdateRequest) -> CourseResponse:
    """Update course details or toggle active/inactive without breaking historical references."""
    course = db.get(Course, course_id)
    if not course:
        raise NotFoundError("Course not found.", error_code="COURSE_NOT_FOUND")

    if req.title is not None and req.title != course.title:
        new_slug = slugify(req.title)
        if not new_slug:
            raise ValidationError("Course title must contain alphanumeric characters.")
        conflict = db.execute(
            select(Course).where(
                ((Course.title == req.title) | (Course.slug == new_slug)) & (Course.id != course.id)
            )
        ).scalar_one_or_none()
        if conflict:
            raise ConflictError(f"Another course named '{req.title}' already exists.", error_code="COURSE_EXISTS")
        course.title = req.title
        course.slug = new_slug

    if req.duration_text is not None:
        course.duration_text = req.duration_text
    if req.level is not None:
        course.level = req.level
    if req.description is not None:
        course.description = req.description
    if req.is_active is not None:
        course.is_active = req.is_active
    if req.display_order is not None:
        course.display_order = req.display_order

    course.updated_at = utc_now()
    db.commit()
    db.refresh(course)

    lead_cnt = db.execute(select(func.count(Lead.id)).where(Lead.course_id == course.id)).scalar_one()
    adm_cnt = db.execute(select(func.count(Admission.id)).where(Admission.course_id == course.id)).scalar_one()

    return CourseResponse(
        id=course.id,
        title=course.title,
        slug=course.slug,
        duration_text=course.duration_text,
        level=course.level,
        description=course.description,
        is_active=course.is_active,
        display_order=course.display_order,
        lead_count=lead_cnt,
        admission_count=adm_cnt,
        created_at=course.created_at,
        updated_at=course.updated_at,
    )

