"""Isolated, idempotent demonstration data seeder for Nobeth Analytics CRM."""

from datetime import datetime, time, timedelta, timezone
import json
from pathlib import Path
from typing import Dict, List, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import PROJECT_ROOT
from app.database.database import SessionLocal, reset_engine
from app.database.models import (
    Activity,
    Admission,
    AppSetting,
    Course,
    EnquirySubmission,
    FollowUp,
    Lead,
    LmsHandoffLog,
    User,
)
from app.database.seed import seed_official_courses
from app.exceptions import ValidationError
from app.schemas.admission import AdmissionConvertRequest
from app.services.admission_service import convert_lead_to_admission
from app.services.auth_service import create_admin_user
from app.utils.datetime_utils import format_local_datetime, utc_now

DEMO_SEED_VERSION = "1.2.0"
DEFAULT_DEMO_DB_PATH = (PROJECT_ROOT / "data" / "demo" / "nobeth_crm_demo.db").resolve()
PRODUCTION_DEFAULT_DB_PATH = (PROJECT_ROOT / "data" / "nobeth_crm.db").resolve()

DEMO_ADMIN_EMAIL = "demo.admin@example.com"
DEMO_ADMIN_NAME = "Ananya Menon (Demo)"
DEMO_ADMIN_PASSWORD = "DemoAdmin2026"


def _ensure_safe_demo_path(target_db_path: Path) -> Path:
    resolved = target_db_path.resolve()
    if resolved == PRODUCTION_DEFAULT_DB_PATH or resolved.name.lower() == "nobeth_crm.db":
        raise ValidationError(
            "Refusing to seed or reset the production/primary database ('nobeth_crm.db'). "
            "Use an isolated demo database path such as 'data/demo/nobeth_crm_demo.db'."
        )
    return resolved


def _ist_dt(days_offset: int, hour: int, minute: int, tz: ZoneInfo, now_local: datetime) -> datetime:
    target_date = now_local.date() + timedelta(days=days_offset)
    return datetime.combine(target_date, time(hour=hour, minute=minute), tzinfo=tz).astimezone(timezone.utc)


def _record_timed_activity(
    db: Session,
    *,
    lead_id: int,
    user_id: Optional[int],
    activity_type: str,
    summary: str,
    created_at: datetime,
    body: Optional[str] = None,
    metadata: Optional[Dict] = None,
) -> Activity:
    act = Activity(
        lead_id=lead_id,
        user_id=user_id,
        activity_type=activity_type,
        summary=summary,
        body=body,
        metadata_json=json.dumps(metadata, ensure_ascii=False) if metadata else None,
        created_at=created_at,
    )
    db.add(act)
    return act


def _populate_interconnected_records(
    db: Session,
    admin: User,
    *,
    marker_key: str = "demo_seed_version",
) -> Dict[str, int]:
    """Populate 20 interconnected leads, 20 follow-ups, 5 admissions, and 80+ activities."""
    seed_official_courses(db)
    courses_by_slug: Dict[str, Course] = {
        c.slug: c for c in db.execute(select(Course)).scalars().all()
    }

    tz = ZoneInfo("Asia/Kolkata")
    now_utc = utc_now()
    now_local = now_utc.astimezone(tz)

    # Guarantee "This Month" vs "Last 30 Days" vs "Older" have distinct records regardless of calendar day
    day_of_month = now_local.day
    this_month_early = -(max(0, min(day_of_month - 1, 2)))
    this_month_mid = -(max(0, min(day_of_month - 1, 4)))
    last_30_offset = -22 if day_of_month <= 20 else -(day_of_month + 2)
    older_offset_1 = -38
    older_offset_2 = -46
    older_offset_3 = -54

    # 20 Interconnected Leads:
    # 3 New, 5 Contacted, 4 Interested, 5 Enrolled (-> 5 Admissions = 25% conversion), 3 Lost
    # All 7 sources & all 6 official courses covered logically
    lead_specs = [
        # --- 3 NEW ---
        {
            "key": "new_1",
            "full_name": "Aarav Deshmukh",
            "phone": "+91 90000 00101",
            "phone_norm": "+919000000101",
            "email": "aarav.deshmukh@example.com",
            "course": "python-for-data-analyst",
            "source": "Website",
            "status": "New",
            "days": 0,
            "hour": 9,
            "message": "Looking for evening Python for Data Analyst cohort details and syllabus.",
            "pref": "Weekdays 6-8 PM",
            "consent": True,
        },
        {
            "key": "new_2",
            "full_name": "Neha Kulkarni",
            "phone": "+91 90000 00102",
            "phone_norm": "+919000000102",
            "email": "neha.kulkarni@example.com",
            "course": "data-visualization-storytelling",
            "source": "Instagram",
            "status": "New",
            "days": this_month_early,
            "hour": 11,
            "message": "Saw Power BI dashboard reel; want fee & batch start dates.",
            "pref": "Afternoons",
            "consent": True,
        },
        {
            "key": "new_3",
            "full_name": "Siddharth Nair",
            "phone": "+91 90000 00103",
            "phone_norm": "+919000000103",
            "email": "siddharth.nair@example.com",
            "course": "sql-relational-databases",
            "source": "LinkedIn",
            "status": "New",
            "days": this_month_mid,
            "hour": 14,
            "message": "Working in QA; wants SQL window functions & query optimization batch.",
            "pref": "Mornings before 11 AM",
            "consent": True,
        },
        # --- 5 CONTACTED ---
        {
            "key": "contacted_5",
            "full_name": "Tanvi Joshi",
            "phone": "+91 90000 00104",
            "phone_norm": "+919000000104",
            "email": "tanvi.joshi@example.com",
            "course": "advanced-excel-vba",
            "source": "WhatsApp",
            "status": "Contacted",
            "days": -1,
            "hour": 16,
            "message": "Enquired about 4-week Excel & VBA automation schedule.",
            "pref": "Anytime",
            "consent": False,
        },
        {
            "key": "contacted_1",
            "full_name": "Rohan Iyer",
            "phone": "+91 90000 00105",
            "phone_norm": "+919000000105",
            "email": "rohan.iyer@example.com",
            "course": "machine-learning-with-python",
            "source": "Website",
            "status": "Contacted",
            "days": this_month_mid,
            "hour": 10,
            "message": "Interested in weekend ML with Python track.",
            "pref": "Evenings",
            "consent": True,
        },
        {
            "key": "contacted_2",
            "full_name": "Kavya Subramanian",
            "phone": "+91 90000 00106",
            "phone_norm": "+919000000106",
            "email": "kavya.s@example.com",
            "course": "r-programming-statistics",
            "source": "Phone Call",
            "status": "Contacted",
            "days": -5,
            "hour": 12,
            "message": "Called reception regarding R & statistics prerequisites.",
            "pref": "11 AM - 2 PM",
            "consent": True,
        },
        {
            "key": "contacted_3",
            "full_name": "Vikramaditya Rao",
            "phone": "+91 90000 00107",
            "phone_norm": "+919000000107",
            "email": "vikram.rao@example.com",
            "course": "sql-relational-databases",
            "source": "Referral",
            "status": "Contacted",
            "days": last_30_offset,
            "hour": 15,
            "message": "Referred by alumni batch; evaluating SQL vs Python start order.",
            "pref": "Weekends",
            "consent": True,
        },
        {
            "key": "contacted_4",
            "full_name": "Pooja Verma",
            "phone": "+91 90000 00108",
            "phone_norm": "+919000000108",
            "email": "pooja.verma@example.com",
            "course": "advanced-excel-vba",
            "source": "Instagram",
            "status": "Contacted",
            "days": -3,
            "hour": 17,
            "message": "Finance analyst seeking VBA macro automation.",
            "pref": "After 6 PM",
            "consent": True,
        },
        # --- 4 INTERESTED ---
        {
            "key": "interested_1",
            "full_name": "Arjun Malhotra",
            "phone": "+91 90000 00109",
            "phone_norm": "+919000000109",
            "email": "arjun.malhotra@example.com",
            "course": "python-for-data-analyst",
            "source": "Website",
            "status": "Interested",
            "days": -4,
            "hour": 11,
            "message": "Attended demo session; finalizing weekday vs weekend slot.",
            "pref": "10 AM - 1 PM",
            "consent": True,
        },
        {
            "key": "interested_2",
            "full_name": "Divya Krishnan",
            "phone": "+91 90000 00110",
            "phone_norm": "+919000000110",
            "email": "divya.krishnan@example.com",
            "course": "data-visualization-storytelling",
            "source": "LinkedIn",
            "status": "Interested",
            "days": last_30_offset + 2,
            "hour": 13,
            "message": "Comparing Power BI capstone project coverage.",
            "pref": "Evenings",
            "consent": True,
        },
        {
            "key": "interested_3",
            "full_name": "Manish Tiwari",
            "phone": "+91 90000 00111",
            "phone_norm": "+919000000111",
            "email": "manish.tiwari@example.com",
            "course": "machine-learning-with-python",
            "source": "Walk-in",
            "status": "Interested",
            "days": -2,
            "hour": 16,
            "message": "Visited centre for syllabus walkthrough; wants 2 days to confirm.",
            "pref": "Afternoons",
            "consent": True,
        },
        {
            "key": "interested_4",
            "full_name": "Riya Chatterjee",
            "phone": "+91 90000 00119",
            "phone_norm": "+919000000119",
            "email": "riya.chatterjee@example.com",
            "course": "r-programming-statistics",
            "source": "Website",
            "status": "Interested",
            "days": -6,
            "hour": 15,
            "message": "Biostatistics researcher comparing R Hypothesis Testing track.",
            "pref": "Weekdays 7-9 PM",
            "consent": True,
        },
        # --- 5 ENROLLED (converted to 5 Admissions) ---
        {
            "key": "enrolled_1",
            "full_name": "Sneha Patel",
            "phone": "+91 90000 00112",
            "phone_norm": "+919000000112",
            "email": "sneha.patel@example.com",
            "course": "python-for-data-analyst",
            "source": "Website",
            "status": "Enrolled",
            "days": this_month_mid - 1 if day_of_month > 5 else -1,
            "hour": 10,
            "message": "Confirmed admission for Python for Data Analyst.",
            "pref": "Mornings",
            "consent": True,
            "lms_mode": "Manually Transferred",
            "lms_ref": "DEMO-REF-001",
        },
        {
            "key": "enrolled_2",
            "full_name": "Karthik Balasubramanian",
            "phone": "+91 90000 00113",
            "phone_norm": "+919000000113",
            "email": "karthik.b@example.com",
            "course": "sql-relational-databases",
            "source": "Referral",
            "status": "Enrolled",
            "days": last_30_offset + 1,
            "hour": 11,
            "message": "Completed counselling and enrolled in SQL batch.",
            "pref": "Evenings",
            "consent": True,
            "lms_mode": "Exported",
            "lms_ref": None,
        },
        {
            "key": "enrolled_3",
            "full_name": "Ishita Banerjee",
            "phone": "+91 90000 00114",
            "phone_norm": "+919000000114",
            "email": "ishita.banerjee@example.com",
            "course": "data-visualization-storytelling",
            "source": "LinkedIn",
            "status": "Enrolled",
            "days": older_offset_1,
            "hour": 12,
            "message": "Enrolled in Power BI cohort.",
            "pref": "Weekends",
            "consent": True,
            "lms_mode": "Manually Transferred",
            "lms_ref": "DEMO-REF-002",
        },
        {
            "key": "enrolled_4",
            "full_name": "Pranav Kulkarni",
            "phone": "+91 90000 00115",
            "phone_norm": "+919000000115",
            "email": "pranav.k@example.com",
            "course": "machine-learning-with-python",
            "source": "WhatsApp",
            "status": "Enrolled",
            "days": -6,
            "hour": 15,
            "message": "Enrolled for upcoming ML with Python cohort.",
            "pref": "Evenings",
            "consent": True,
            "lms_mode": "Ready for Handoff",
            "lms_ref": None,
        },
        {
            "key": "enrolled_5",
            "full_name": "Aditi Menon",
            "phone": "+91 90000 00120",
            "phone_norm": "+919000000120",
            "email": "aditi.menon@example.com",
            "course": "advanced-excel-vba",
            "source": "Walk-in",
            "status": "Enrolled",
            "days": last_30_offset + 5,
            "hour": 14,
            "message": "Joined Excel & VBA financial modelling cohort.",
            "pref": "Weekends",
            "consent": True,
            "lms_mode": "Exported",
            "lms_ref": None,
        },
        # --- 3 LOST ---
        {
            "key": "lost_1",
            "full_name": "Deepak Sharma",
            "phone": "+91 90000 00116",
            "phone_norm": "+919000000116",
            "email": "deepak.sharma@example.com",
            "course": "advanced-excel-vba",
            "source": "Instagram",
            "status": "Lost",
            "lost_reason": "Relocated for new job; postponed upskilling until next quarter.",
            "days": older_offset_2,
            "hour": 10,
            "message": "Enquired about Excel dashboards.",
            "pref": "Evenings",
            "consent": True,
        },
        {
            "key": "lost_2",
            "full_name": "Meghna Reddy",
            "phone": "+91 90000 00117",
            "phone_norm": "+919000000117",
            "email": "meghna.reddy@example.com",
            "course": "r-programming-statistics",
            "source": "Phone Call",
            "status": "Lost",
            "lost_reason": "Required in-person morning timing not available this month.",
            "days": last_30_offset + 4,
            "hour": 13,
            "message": "Looking for morning R programming classes.",
            "pref": "8-10 AM",
            "consent": True,
        },
        {
            "key": "lost_3",
            "full_name": "Harshvardhan Joshi",
            "phone": "+91 90000 00118",
            "phone_norm": "+919000000118",
            "email": "harsh.joshi@example.com",
            "course": "python-for-data-analyst",
            "source": "Website",
            "status": "Lost",
            "lost_reason": "Employer sponsored an internal training program instead.",
            "days": older_offset_3,
            "hour": 17,
            "message": "Evaluated Python data analyst program.",
            "pref": "Weekends",
            "consent": True,
        },
    ]

    leads_by_key: Dict[str, Lead] = {}
    for idx, spec in enumerate(lead_specs, start=1):
        course = courses_by_slug[spec["course"]]
        created_at = _ist_dt(spec["days"], spec["hour"], 15, tz, now_local)
        initial_status = "Interested" if spec["status"] == "Enrolled" else spec["status"]
        lead = Lead(
            full_name=spec["full_name"],
            phone=spec["phone"],
            phone_normalized=spec["phone_norm"],
            email=spec["email"],
            email_normalized=spec["email"].lower() if spec["email"] else None,
            course_id=course.id,
            course_name_snapshot=course.title,
            source=spec["source"],
            source_details="Demo Dataset" if spec["source"] != "Website" else "Public Website Enquiry Form",
            status=initial_status,
            lost_reason=spec.get("lost_reason"),
            message=spec["message"],
            preferred_contact_time=spec["pref"],
            consent_given=spec["consent"],
            consent_text="I agree to be contacted by Nobeth Analytics regarding this enquiry." if spec["consent"] else None,
            consent_at=created_at if spec["consent"] else None,
            is_archived=False,
            created_by_id=None if spec["source"] == "Website" else admin.id,
            created_at=created_at,
            updated_at=created_at + timedelta(hours=2),
        )
        db.add(lead)
        db.flush()
        leads_by_key[spec["key"]] = lead

        lead_summary = (
            "Website enquiry received"
            if spec["source"] == "Website"
            else f"Lead added ({spec['source']})"
        )
        _record_timed_activity(
            db,
            lead_id=lead.id,
            user_id=None if spec["source"] == "Website" else admin.id,
            activity_type="lead_created",
            summary=lead_summary,
            body=spec["message"],
            created_at=created_at,
            metadata={"source": spec["source"], "course": course.title},
        )

        if spec["source"] == "Website":
            db.add(
                EnquirySubmission(
                    idempotency_key=f"demo-enq-{idx:03d}",
                    lead_id=lead.id,
                    full_name=lead.full_name,
                    phone=lead.phone,
                    phone_normalized=lead.phone_normalized,
                    email=lead.email,
                    email_normalized=lead.email_normalized,
                    course_id=course.id,
                    message=spec["message"],
                    consent_given=True,
                    consent_text="I agree to be contacted by Nobeth Analytics regarding this enquiry.",
                    consent_at=created_at,
                    status="created_lead",
                    created_at=created_at,
                )
            )

    db.commit()

    # Chronological calls & notes across Contacted, Interested, Enrolled, and Lost leads
    interactions = [
        ("contacted_1", "call_logged", "Call logged: Answered", "Discussed ML prerequisites; sent module outline on email.", 1),
        ("contacted_1", "note_added", "Note added", "Rohan already knows NumPy and Pandas; interested in weekend batch.", 2),
        ("contacted_2", "call_logged", "Call logged: Call Back Requested", "Kavya was in a meeting; requested callback tomorrow afternoon.", 3),
        ("contacted_3", "call_logged", "Call logged: Answered", "Explained SQL joins, window functions, and query optimization labs.", 4),
        ("contacted_4", "note_added", "Note added", "Shared Excel & VBA 4-week curriculum PDF.", 2),
        ("contacted_5", "call_logged", "Call logged: Answered", "Reviewed Excel Power Query basics and weekday timing options.", 2),
        ("contacted_5", "note_added", "Note added", "Tanvi requested EMI & fee breakdown over WhatsApp.", 3),
        ("interested_1", "call_logged", "Call logged: Answered", "Arjun attended live Python demo and loved the Plotly Dash module.", 2),
        ("interested_1", "note_added", "Note added", "Needs final confirmation on evening batch timings by tonight.", 4),
        ("interested_2", "call_logged", "Call logged: Answered", "Reviewed Power BI DAX & Star Schema capstone deliverables.", 3),
        ("interested_3", "note_added", "Note added", "Walked through ML deployment & MLOps project in person.", 2),
        ("interested_4", "call_logged", "Call logged: Answered", "Discussed R statistical modeling & clinical dataset labs.", 2),
        ("interested_4", "note_added", "Note added", "Shortlisted for next Monday cohort pending scholarship check.", 4),
        ("enrolled_1", "note_added", "Note added", "Confirmed weekend Python batch onboarding and fee receipt.", 4),
        ("enrolled_2", "note_added", "Note added", "Requested SQL practice dataset pack ahead of cohort start.", 3),
        ("enrolled_3", "note_added", "Note added", "Completed counsellor orientation and timetable confirmation.", 3),
        ("enrolled_4", "note_added", "Note added", "Verified prerequisite familiarity and confirmed batch onboarding slot.", 3),
        ("enrolled_5", "call_logged", "Call logged: Answered", "Finalized weekend Excel & VBA seat allocation.", 2),
        ("enrolled_5", "note_added", "Note added", "Shared pre-course workbook templates and onboarding checklist.", 4),
        ("lost_1", "call_logged", "Call logged: Answered", "Deepak confirmed relocation; marked Lost with reason.", 4),
        ("lost_2", "call_logged", "Call logged: Answered", "Morning slot unavailable; prospect declined evening batch.", 3),
        ("lost_3", "note_added", "Note added", "Closed after employer-sponsored internal training confirmation.", 5),
    ]
    for lkey, atype, summ, body, hrs_after in interactions:
        lead = leads_by_key[lkey]
        ts = lead.created_at + timedelta(hours=hrs_after)
        _record_timed_activity(
            db,
            lead_id=lead.id,
            user_id=admin.id,
            activity_type=atype,
            summary=summ,
            body=body,
            created_at=ts,
        )
        lead.updated_at = max(lead.updated_at, ts)
    db.commit()

    # Convert the 5 Enrolled leads via the transactional admission workflow
    for spec in [s for s in lead_specs if s["status"] == "Enrolled"]:
        lead = leads_by_key[spec["key"]]
        adm_date = (lead.created_at.astimezone(tz) + timedelta(days=2)).date()
        if adm_date > now_local.date():
            adm_date = now_local.date()
        adm_resp = convert_lead_to_admission(
            db,
            lead.id,
            AdmissionConvertRequest(
                course_id=lead.course_id,
                admission_date=adm_date,
                email=lead.email,
                notes="Sample admission record created via transactional conversion workflow.",
            ),
            admin,
        )
        adm_row = db.get(Admission, adm_resp.id)
        if spec["lms_mode"] == "Exported":
            adm_row.lms_handoff_status = "Exported"
            adm_row.lms_handoff_method = "manual_export"
            db.add(
                LmsHandoffLog(
                    admission_id=adm_row.id,
                    user_id=admin.id,
                    action="exported_csv",
                    status_after="Exported",
                    details_json=json.dumps({"demo": True, "format": "csv"}),
                    created_at=now_utc - timedelta(hours=6),
                )
            )
        elif spec["lms_mode"] == "Manually Transferred":
            adm_row.lms_handoff_status = "Manually Transferred"
            adm_row.lms_student_id = spec["lms_ref"]
            adm_row.lms_handoff_method = "manual_confirmation"
            adm_row.lms_synced_at = now_utc - timedelta(hours=3)
            db.add(
                LmsHandoffLog(
                    admission_id=adm_row.id,
                    user_id=admin.id,
                    action="manual_confirmed",
                    status_after="Manually Transferred",
                    lms_student_ref=spec["lms_ref"],
                    details_json=json.dumps({"demo": True, "note": "Illustrative demo handoff reference"}),
                    created_at=now_utc - timedelta(hours=3),
                )
            )
        db.commit()

    # 20 Connected Follow-ups:
    # 4 Overdue, 4 Due Today, 6 Upcoming, 4 Completed, 2 Cancelled
    # Pending follow-ups strictly exist ONLY on New/Contacted/Interested leads
    fu_specs = [
        # 4 Overdue
        ("contacted_2", "Callback on R & Statistics prerequisites", -1, 11, 0, "Pending", "Requested callback after her afternoon meeting."),
        ("interested_2", "Share Power BI capstone sample & confirm seat", -2, 16, 30, "Pending", "Confirm evening batch availability."),
        ("contacted_5", "Share WhatsApp EMI fee schedule for Excel & VBA", -1, 14, 15, "Pending", "Confirm 2-installment option details."),
        ("interested_4", "Send R hypothesis testing syllabus overview", -2, 12, 0, "Pending", "Share clinical statistics capstone dataset list."),
        # 4 Due Today (23:40-23:55 IST today so always Due Today regardless of current hour)
        ("interested_1", "Final batch timing confirmation with Arjun", 0, 23, 40, "Pending", "Arjun asked to confirm evening 7 PM slot today."),
        ("contacted_1", "Send Python ML syllabus follow-up call", 0, 23, 45, "Pending", "Verify whether he prefers weekend or weekday batch."),
        ("new_1", "Initial welcome call for Python Data Analyst enquiry", 0, 23, 50, "Pending", "Introduce curriculum and schedule live demo."),
        ("interested_4", "Confirm Monday R batch scholarship & onboarding", 0, 23, 55, "Pending", "Finalize fee receipt and seat reservation."),
        # 6 Upcoming
        ("interested_3", "Follow up after Manish reviews ML syllabus", 2, 11, 0, "Pending", "Walk-in prospect deciding between SQL and ML."),
        ("contacted_3", "Check referral confirmation with Vikramaditya", 4, 15, 0, "Pending", "Verify start date preference."),
        ("contacted_4", "Follow up on Excel & VBA fee breakdown", 6, 17, 30, "Pending", "Confirm corporate reimbursement check."),
        ("new_2", "Call Neha regarding Power BI reel enquiry", 1, 10, 30, "Pending", "Discuss dashboard portfolio projects."),
        ("new_3", "Connect with Siddharth on morning SQL cohort", 3, 10, 0, "Pending", "Share weekday 9 AM batch timetable."),
        ("contacted_5", "Follow up before Excel macro cohort cutoff", 5, 16, 0, "Pending", "Check corporate approval status."),
        # 4 Completed (historical)
        ("enrolled_1", "Initial counselling call with Sneha", -4, 10, 30, "Completed", "Covered Python curriculum and confirmed enrollment."),
        ("enrolled_2", "SQL syllabus & fee discussion", -8, 14, 0, "Completed", "Confirmed SQL batch schedule."),
        ("interested_1", "Invite Arjun to Python demo class", -3, 18, 0, "Completed", "Prospect attended live demo."),
        ("enrolled_5", "Walk-in follow-up & Excel seat confirmation", -5, 15, 30, "Completed", "Completed workbook review and confirmed admission."),
        # 2 Cancelled (historical)
        ("lost_1", "Follow-up check on Excel batch", -10, 11, 0, "Cancelled", "Cancelled after prospect relocated for new role."),
        ("lost_2", "Check morning R cohort interest", -9, 12, 30, "Cancelled", "Cancelled when morning slot proved unavailable."),
    ]

    for lkey, title, day_off, hr, mn, status_val, notes_val in fu_specs:
        lead = leads_by_key[lkey]
        due_at = _ist_dt(day_off, hr, mn, tz, now_local)
        fu = FollowUp(
            lead_id=lead.id,
            created_by_id=admin.id,
            title=title,
            notes=notes_val,
            due_at=due_at,
            status=status_val,
            completed_at=(due_at + timedelta(minutes=25)) if status_val == "Completed" else None,
            cancelled_at=(due_at + timedelta(hours=1)) if status_val == "Cancelled" else None,
            cancellation_reason=notes_val if status_val == "Cancelled" else None,
            created_at=min(due_at - timedelta(hours=12), now_utc - timedelta(hours=1)),
            updated_at=now_utc,
        )
        db.add(fu)
        db.flush()

        _record_timed_activity(
            db,
            lead_id=lead.id,
            user_id=admin.id,
            activity_type="followup_created",
            summary=f"Follow-up scheduled: {title}",
            body=notes_val,
            created_at=fu.created_at,
            metadata={"followup_id": fu.id, "due_display": format_local_datetime(due_at, "Asia/Kolkata")},
        )
        if status_val == "Completed":
            _record_timed_activity(
                db,
                lead_id=lead.id,
                user_id=admin.id,
                activity_type="followup_completed",
                summary=f"Follow-up completed: {title}",
                created_at=fu.completed_at,
                metadata={"followup_id": fu.id},
            )
        elif status_val == "Cancelled":
            _record_timed_activity(
                db,
                lead_id=lead.id,
                user_id=admin.id,
                activity_type="followup_cancelled",
                summary=f"Follow-up cancelled: {title}",
                body=notes_val,
                created_at=fu.cancelled_at,
                metadata={"followup_id": fu.id},
            )

    # Ensure realistic recency order on Dashboard so an Interested lead with notes
    # and a Due Today follow-up sits at the top alongside New/Contacted/Enrolled mix.
    recency_base = utc_now() + timedelta(seconds=5)
    recency_order = [
        "interested_1",
        "new_1",
        "contacted_1",
        "interested_4",
        "enrolled_5",
        "interested_2",
        "new_2",
        "contacted_5",
        "enrolled_4",
        "enrolled_3",
        "enrolled_2",
        "enrolled_1",
    ]
    for offset_min, rkey in enumerate(recency_order):
        if rkey in leads_by_key:
            leads_by_key[rkey].updated_at = recency_base - timedelta(minutes=offset_min * 5)

    db.merge(AppSetting(key=marker_key, value=DEMO_SEED_VERSION, updated_at=now_utc))
    db.commit()

    return {
        "leads": db.query(Lead).count(),
        "courses": db.query(Course).count(),
        "follow_ups": db.query(FollowUp).count(),
        "admissions": db.query(Admission).count(),
        "activities": db.query(Activity).count(),
    }


def seed_demo_database(
    *,
    demo_db_path: Optional[Path] = None,
    reset: bool = False,
) -> Dict[str, object]:
    """
    Create and populate an isolated demo SQLite database with 20 interconnected leads,
    20 follow-ups, 5 admissions, realistic notes, call logs, and activity timelines.
    """
    from app.config import get_settings
    from app.main import run_database_migrations
    import os

    target = _ensure_safe_demo_path(demo_db_path or DEFAULT_DEMO_DB_PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    (target.parent / "backups").mkdir(parents=True, exist_ok=True)

    if reset and target.exists():
        reset_engine()
        for suffix in ("", "-wal", "-shm"):
            p = Path(str(target) + suffix)
            if p.exists():
                p.unlink()

    # Temporarily point settings to the isolated demo DB
    prev_db = os.environ.get("DATABASE_PATH")
    prev_data = os.environ.get("DATA_DIR")
    prev_backup = os.environ.get("BACKUP_DIR")
    prev_demo = os.environ.get("DEMO_MODE")

    os.environ["DATABASE_PATH"] = str(target)
    os.environ["DATA_DIR"] = str(target.parent)
    os.environ["BACKUP_DIR"] = str(target.parent / "backups")
    os.environ["DEMO_MODE"] = "true"
    get_settings.cache_clear()
    reset_engine()

    try:
        run_database_migrations()
        db = SessionLocal()
        try:
            existing_marker = db.get(AppSetting, "demo_seed_version")
            if existing_marker and not reset:
                return {
                    "seeded": False,
                    "message": "Demo database already initialized (use --reset to rebuild demo DB).",
                    "db_path": str(target),
                    "leads": db.query(Lead).count(),
                    "follow_ups": db.query(FollowUp).count(),
                    "admissions": db.query(Admission).count(),
                }

            seed_official_courses(db)
            admin = db.execute(select(User).where(User.email == DEMO_ADMIN_EMAIL)).scalar_one_or_none()
            if not admin:
                admin = create_admin_user(
                    db,
                    email=DEMO_ADMIN_EMAIL,
                    full_name=DEMO_ADMIN_NAME,
                    password=DEMO_ADMIN_PASSWORD,
                )

            counts = _populate_interconnected_records(db, admin, marker_key="demo_seed_version")
            return {
                "seeded": True,
                "message": "Isolated demo database seeded successfully.",
                "db_path": str(target),
                "demo_admin_email": DEMO_ADMIN_EMAIL,
                "demo_admin_password": DEMO_ADMIN_PASSWORD,
                **counts,
            }
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    finally:
        for k, v in (
            ("DATABASE_PATH", prev_db),
            ("DATA_DIR", prev_data),
            ("BACKUP_DIR", prev_backup),
            ("DEMO_MODE", prev_demo),
        ):
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        get_settings.cache_clear()
        reset_engine()


def seed_primary_if_empty() -> Dict[str, object]:
    """
    Safely populate the configured primary SQLite database ONLY when:
    1. APP_ENV is not 'production',
    2. There are zero existing leads, follow-ups, or admissions, and
    3. An existing active staff admin account already exists (kept completely intact).
    """
    from app.config import get_settings
    from app.main import run_database_migrations
    from app.services.backup_service import create_sqlite_backup

    settings = get_settings()
    if settings.app_env == "production":
        raise ValidationError("Sample population is blocked when APP_ENV=production.")

    run_database_migrations()
    db = SessionLocal()
    try:
        lead_count = db.query(Lead).count()
        fu_count = db.query(FollowUp).count()
        adm_count = db.query(Admission).count()
        if lead_count > 0 or fu_count > 0 or adm_count > 0:
            return {
                "seeded": False,
                "message": "Database already contains CRM records; skipping sample population to protect existing data.",
                "db_path": str(settings.resolved_database_path),
                "leads": lead_count,
                "follow_ups": fu_count,
                "admissions": adm_count,
            }

        admin = db.execute(
            select(User).where(User.is_active == True).order_by(User.id.asc())  # noqa: E712
        ).scalar_one_or_none()
        if not admin:
            raise ValidationError(
                "No active staff admin account exists yet. Create your admin login first via 'python -m app.cli create-admin'."
            )

        backup_path = create_sqlite_backup()
        counts = _populate_interconnected_records(db, admin, marker_key="sample_data_seeded_version")
        return {
            "seeded": True,
            "message": "Sample dataset safely populated into empty database (existing admin account preserved).",
            "db_path": str(settings.resolved_database_path),
            "backup_path": str(backup_path),
            "admin_email": admin.email,
            **counts,
        }
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def ensure_demo_data_seeded_in_current_db() -> bool:
    """
    Auto-seed isolated Demo Mode databases on server startup (e.g., Render preview)
    only when DEMO_MODE=true, APP_ENV != 'production', database is file-backed and
    not 'nobeth_crm.db', and no users/leads exist yet.
    """
    from app.config import get_settings

    settings = get_settings()
    if not settings.demo_mode or settings.is_production or settings.database_path == ":memory:":
        return False

    _ensure_safe_demo_path(settings.resolved_database_path)

    db = SessionLocal()
    try:
        if db.get(AppSetting, "demo_seed_version") is not None:
            return False
        if db.query(User).count() > 0 or db.query(Lead).count() > 0:
            return False

        seed_official_courses(db)
        admin = create_admin_user(
            db,
            email=DEMO_ADMIN_EMAIL,
            full_name=DEMO_ADMIN_NAME,
            password=DEMO_ADMIN_PASSWORD,
        )
        _populate_interconnected_records(db, admin, marker_key="demo_seed_version")
        return True
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
