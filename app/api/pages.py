"""Server-rendered HTML pages served directly by FastAPI using Jinja2 templates."""

from pathlib import Path
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app import __version__
from app.config import get_settings
from app.database.database import get_db
from app.database.models import User
from app.dependencies import get_optional_user
from app.exceptions import NotFoundError
from app.security import clear_session_cookies
from app.services.auth_service import has_any_admin, to_user_profile
from app.services.course_service import list_courses
from app.services.followup_service import count_due_followups
from app.services.lead_service import get_lead_detail
from app.utils.datetime_utils import greeting_for_hour
from app.utils.validators import VALID_CALL_OUTCOMES, VALID_SOURCES, VALID_STATUSES

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(tags=["Pages"], include_in_schema=False)


def _login_redirect(request: Request) -> RedirectResponse:
    target = request.url.path
    if request.url.query:
        target = f"{target}?{request.url.query}"
    resp = RedirectResponse(url=f"/login?next={quote(target)}", status_code=302)
    clear_session_cookies(resp)
    return resp


def _common_page_context(
    request: Request,
    db: Session,
    current_user: User,
    *,
    active_nav: str,
    page_title: str,
    page_subtitle: str,
) -> dict:
    settings = get_settings()
    courses = list_courses(db, include_inactive=True)
    active_courses = [c for c in courses if c.is_active]
    return {
        "request": request,
        "app_name": settings.app_name,
        "app_version": __version__,
        "timezone": settings.timezone,
        "demo_mode": settings.demo_mode,
        "current_user": to_user_profile(current_user),
        "csrf_token": getattr(request.state, "csrf_token", ""),
        "active_nav": active_nav,
        "page_title": page_title,
        "page_subtitle": page_subtitle,
        "followups_due_badge": count_due_followups(db),
        "courses": courses,
        "active_courses": active_courses,
        "lead_sources": list(VALID_SOURCES),
        "lead_statuses": list(VALID_STATUSES),
        "call_outcomes": list(VALID_CALL_OUTCOMES),
        "lms_integration_enabled": settings.lms_integration_enabled,
    }


@router.get("/")
def root_redirect(current_user: Optional[User] = Depends(get_optional_user)):
    """Redirect root URL to dashboard when authenticated, otherwise login."""
    if current_user:
        return RedirectResponse(url="/dashboard", status_code=302)
    return RedirectResponse(url="/login", status_code=302)


@router.get("/login", response_class=HTMLResponse)
def login_page(
    request: Request,
    next: Optional[str] = None,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Render staff sign-in page."""
    if current_user:
        return RedirectResponse(url="/dashboard", status_code=302)
    settings = get_settings()
    safe_next = next if (next and next.startswith("/") and not next.startswith("//")) else "/dashboard"
    return templates.TemplateResponse(
        request,
        "login.html",
        {
            "app_name": settings.app_name,
            "has_admin": has_any_admin(db),
            "next_url": safe_next,
            "demo_mode": settings.demo_mode,
        },
    )


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(
    request: Request,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Render main admissions overview dashboard."""
    if not current_user:
        return _login_redirect(request)
    settings = get_settings()
    ctx = _common_page_context(
        request,
        db,
        current_user,
        active_nav="dashboard",
        page_title=greeting_for_hour(settings.timezone),
        page_subtitle="Here's your admissions overview.",
    )
    return templates.TemplateResponse(request, "dashboard.html", ctx)


@router.get("/leads", response_class=HTMLResponse)
def leads_page(
    request: Request,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Render full lead management page."""
    if not current_user:
        return _login_redirect(request)
    ctx = _common_page_context(
        request,
        db,
        current_user,
        active_nav="leads",
        page_title="Leads",
        page_subtitle="Manage enquiries, pipeline stages, calls, and follow-ups.",
    )
    return templates.TemplateResponse(request, "leads.html", ctx)


@router.get("/leads/{lead_id}", response_class=HTMLResponse)
def lead_detail_page(
    lead_id: int,
    request: Request,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Render complete lead profile, timeline, call logging, and admission conversion page."""
    if not current_user:
        return _login_redirect(request)
    try:
        lead = get_lead_detail(db, lead_id)
    except NotFoundError:
        return RedirectResponse(url="/leads", status_code=302)

    ctx = _common_page_context(
        request,
        db,
        current_user,
        active_nav="leads",
        page_title=lead.full_name,
        page_subtitle=f"{lead.course_title} · {lead.status}",
    )
    ctx["lead"] = lead
    ctx["lead_id"] = lead.id
    return templates.TemplateResponse(request, "lead_detail.html", ctx)


@router.get("/follow-ups", response_class=HTMLResponse)
def followups_page(
    request: Request,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Render follow-up task queue grouped by overdue, due today, upcoming, and completed."""
    if not current_user:
        return _login_redirect(request)
    ctx = _common_page_context(
        request,
        db,
        current_user,
        active_nav="followups",
        page_title="Follow-ups",
        page_subtitle="Track overdue reminders, today's calls, and upcoming commitments.",
    )
    return templates.TemplateResponse(request, "followups.html", ctx)


@router.get("/admissions", response_class=HTMLResponse)
def admissions_page(
    request: Request,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Render confirmed admissions and LMS handoff tracking page."""
    if not current_user:
        return _login_redirect(request)
    ctx = _common_page_context(
        request,
        db,
        current_user,
        active_nav="admissions",
        page_title="Admissions",
        page_subtitle="Confirmed student enrollments and Nobeth LMS handoff tracking.",
    )
    return templates.TemplateResponse(request, "admissions.html", ctx)


@router.get("/reports", response_class=HTMLResponse)
def reports_page(
    request: Request,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Render cohort-accurate admissions reports page."""
    if not current_user:
        return _login_redirect(request)
    ctx = _common_page_context(
        request,
        db,
        current_user,
        active_nav="reports",
        page_title="Reports",
        page_subtitle="Lead conversion metrics by course, source, and date period.",
    )
    return templates.TemplateResponse(request, "reports.html", ctx)


@router.get("/settings", response_class=HTMLResponse)
def settings_page(
    request: Request,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Render minimal settings page: profile, password, courses, and SQLite backup status."""
    if not current_user:
        return _login_redirect(request)
    ctx = _common_page_context(
        request,
        db,
        current_user,
        active_nav="settings",
        page_title="Settings",
        page_subtitle="Manage your account, course catalog, and database backups.",
    )
    return templates.TemplateResponse(request, "settings.html", ctx)


@router.get("/enquiry", response_class=HTMLResponse)
def public_enquiry_page(request: Request, db: Session = Depends(get_db)):
    """Render public standalone prospective student enquiry page."""
    settings = get_settings()
    courses = list_courses(db, include_inactive=False)
    return templates.TemplateResponse(
        request,
        "enquiry.html",
        {
            "app_name": settings.app_name,
            "courses": courses,
        },
    )

