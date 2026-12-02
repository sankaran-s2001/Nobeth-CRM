"""Cohort-accurate reporting and dashboard metrics service."""

from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.models import Admission, Course, Lead
from app.exceptions import ValidationError
from app.schemas.report import CourseBreakdownItem, ReportSummaryResponse, SourceBreakdownItem
from app.services.followup_service import count_due_followups
from app.utils.datetime_utils import (
    local_date_range_to_utc,
    to_local_datetime,
    utc_now,
)


def _valid_cohort_filter():
    """Exclude leads that were merged away as duplicates so cohort totals are never double-counted."""
    return or_(
        Lead.duplicate_resolution_status.is_(None),
        Lead.duplicate_resolution_status != "merged",
    )


def get_dashboard_summary(db: Session) -> Dict:
    """
    Compute live dashboard summary cards strictly from active database records:
    - total_leads: active (non-archived) leads
    - followups_due: pending follow-ups overdue or due today
    - enrolled: actual admission records
    - conversion_rate: actual percentage of active leads enrolled (safe against zero division)
    """
    total_leads = db.execute(
        select(func.count(Lead.id)).where(Lead.is_archived.is_(False))
    ).scalar_one()

    enrolled_count = db.execute(select(func.count(Admission.id))).scalar_one()

    # For conversion rate on active pipeline + enrolled records: use valid non-merged leads
    enrolled_active_leads = db.execute(
        select(func.count(Lead.id)).where(Lead.is_archived.is_(False), Lead.status == "Enrolled")
    ).scalar_one()

    followups_due = count_due_followups(db)

    if total_leads > 0:
        conversion_rate = round((enrolled_active_leads / total_leads) * 100.0, 1)
    else:
        conversion_rate = 0.0

    return {
        "total_leads": total_leads,
        "followups_due": followups_due,
        "enrolled": enrolled_count,
        "conversion_rate": conversion_rate,
    }


def resolve_report_period(
    period: str,
    start_date_str: Optional[str] = None,
    end_date_str: Optional[str] = None,
) -> Tuple[str, str, Optional[date], Optional[date], Optional[datetime], Optional[datetime]]:
    """Resolve reporting period into timezone-aware UTC [start_utc, end_utc) bounds."""
    settings = get_settings()
    tz = settings.timezone
    now_local = to_local_datetime(utc_now(), tz)
    today_local = now_local.date()

    p = (period or "all_time").strip().lower()
    if p == "all_time":
        return "all_time", "All Time", None, None, None, None

    if p == "this_month":
        start_d = today_local.replace(day=1)
        end_d = today_local
        s_utc, e_utc = local_date_range_to_utc(start_d, end_d, tz_name=tz)
        return "this_month", f"This Month ({start_d.strftime('%b %Y')})", start_d, end_d, s_utc, e_utc

    if p == "last_30_days":
        start_d = today_local - timedelta(days=29)
        end_d = today_local
        s_utc, e_utc = local_date_range_to_utc(start_d, end_d, tz_name=tz)
        return "last_30_days", "Last 30 Days", start_d, end_d, s_utc, e_utc

    if p == "custom":
        if not start_date_str or not end_date_str:
            raise ValidationError("Both start_date and end_date are required for a custom date range.")
        try:
            start_d = date.fromisoformat(start_date_str.strip())
            end_d = date.fromisoformat(end_date_str.strip())
        except ValueError as exc:
            raise ValidationError("Invalid date format. Use YYYY-MM-DD.") from exc
        if start_d > end_d:
            raise ValidationError("Start date cannot be after end date.")
        s_utc, e_utc = local_date_range_to_utc(start_d, end_d, tz_name=tz)
        return "custom", f"{start_d.isoformat()} to {end_d.isoformat()}", start_d, end_d, s_utc, e_utc

    raise ValidationError("Period must be one of: all_time, this_month, last_30_days, custom.")


def generate_report(
    db: Session,
    *,
    period: str = "all_time",
    start_date_str: Optional[str] = None,
    end_date_str: Optional[str] = None,
) -> ReportSummaryResponse:
    """
    Generate cohort-consistent admission reports.
    Formula: Enrolled leads created in period / Total valid leads created in period * 100.
    Preserves historical records even if a lead was later archived (excludes merged duplicates).
    """
    norm_period, label, start_d, end_d, start_utc, end_utc = resolve_report_period(
        period, start_date_str, end_date_str
    )

    conditions = [_valid_cohort_filter()]
    if start_utc is not None and end_utc is not None:
        conditions.append(Lead.created_at >= start_utc)
        conditions.append(Lead.created_at < end_utc)

    where_clause = and_(*conditions)

    leads = db.execute(
        select(Lead.id, Lead.status, Lead.source, Lead.course_id, Lead.course_name_snapshot, Lead.is_archived)
        .where(where_clause)
    ).all()

    total_leads = len(leads)
    status_counts = {"New": 0, "Contacted": 0, "Interested": 0, "Enrolled": 0, "Lost": 0}
    archived_count = 0
    course_stats: Dict[int, Dict] = {}
    source_stats: Dict[str, Dict] = {}

    for _lid, st, src, cid, cname, is_arch in leads:
        if st in status_counts:
            status_counts[st] += 1
        if is_arch:
            archived_count += 1

        c_entry = course_stats.setdefault(
            cid, {"course_id": cid, "course_title": cname, "total": 0, "enrolled": 0}
        )
        c_entry["total"] += 1
        if st == "Enrolled":
            c_entry["enrolled"] += 1

        s_entry = source_stats.setdefault(src, {"source": src, "total": 0, "enrolled": 0})
        s_entry["total"] += 1
        if st == "Enrolled":
            s_entry["enrolled"] += 1

    # Also include active courses with 0 leads in this period so report tables remain complete
    all_courses = db.execute(select(Course).order_by(Course.display_order.asc())).scalars().all()
    for c in all_courses:
        if c.id not in course_stats and c.is_active:
            course_stats[c.id] = {
                "course_id": c.id,
                "course_title": c.title,
                "total": 0,
                "enrolled": 0,
            }

    by_course: List[CourseBreakdownItem] = []
    for item in sorted(course_stats.values(), key=lambda x: (-x["total"], x["course_title"])):
        rate = round((item["enrolled"] / item["total"]) * 100.0, 1) if item["total"] > 0 else 0.0
        by_course.append(
            CourseBreakdownItem(
                course_id=item["course_id"],
                course_title=item["course_title"],
                total_leads=item["total"],
                enrolled_leads=item["enrolled"],
                conversion_rate=rate,
            )
        )

    by_source: List[SourceBreakdownItem] = []
    for item in sorted(source_stats.values(), key=lambda x: (-x["total"], x["source"])):
        rate = round((item["enrolled"] / item["total"]) * 100.0, 1) if item["total"] > 0 else 0.0
        by_source.append(
            SourceBreakdownItem(
                source=item["source"],
                total_leads=item["total"],
                enrolled_leads=item["enrolled"],
                conversion_rate=rate,
            )
        )

    enrolled_leads = status_counts["Enrolled"]
    conversion_rate = round((enrolled_leads / total_leads) * 100.0, 1) if total_leads > 0 else 0.0

    return ReportSummaryResponse(
        period=norm_period,
        period_label=label,
        start_date=start_d.isoformat() if start_d else None,
        end_date=end_d.isoformat() if end_d else None,
        total_leads=total_leads,
        new_leads=status_counts["New"],
        contacted_leads=status_counts["Contacted"],
        interested_leads=status_counts["Interested"],
        enrolled_leads=enrolled_leads,
        lost_leads=status_counts["Lost"],
        archived_leads=archived_count,
        followups_due=count_due_followups(db),
        conversion_rate=conversion_rate,
        conversion_formula_note=(
            "Conversion Rate = (Leads created in selected period reaching Enrolled / "
            "Total valid leads created in selected period) x 100"
        ),
        by_course=by_course,
        by_source=by_source,
    )

