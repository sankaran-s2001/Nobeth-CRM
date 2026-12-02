"""Nobeth LMS handoff service: verified LMS API client + manual JSON/CSV export & confirmation."""

import csv
import io
import json
import secrets
from typing import Any, Callable, Dict, Optional, Tuple

import httpx
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.database.models import Admission, LmsHandoffLog, User
from app.exceptions import ExternalServiceError, NotFoundError, ValidationError
from app.logging_config import logger
from app.schemas.admission import AdmissionResponse, LmsManualConfirmRequest
from app.services.activity_service import record_activity
from app.services.admission_service import get_admission_detail
from app.utils.datetime_utils import utc_now


def build_lms_export_payload(admission: Admission) -> Dict[str, Any]:
    """
    Build the exact student + enrollment payload aligned with verified Nobeth LMS endpoints:
    - POST /api/v1/mentor/students (CreateStudentRequest: email, full_name, phone, status)
    - POST /api/v1/mentor/students/{student_id}/enroll (EnrollStudentRequest: course_id)
    """
    course_slug = admission.course.slug if admission.course else ""
    return {
        "admission_code": admission.admission_code,
        "admission_date": admission.admission_date.isoformat(),
        "student": {
            "full_name": admission.student_name,
            "email": admission.email or "",
            "phone": admission.phone_normalized,
            "status": "active",
        },
        "course": {
            "title": admission.course_name_snapshot,
            "slug": course_slug,
        },
        "lms_handoff_status": admission.lms_handoff_status,
        "lms_student_id": admission.lms_student_id or "",
        "notes": admission.notes or "",
    }


def export_admission_for_lms(
    db: Session, admission_id: int, fmt: str, user: User
) -> Tuple[str, str, bytes]:
    """
    Export admitted student details as JSON or CSV for manual LMS creation.
    Returns (filename, content_type, file_bytes).
    """
    fmt_clean = (fmt or "csv").strip().lower()
    if fmt_clean not in ("csv", "json"):
        raise ValidationError("Export format must be 'csv' or 'json'.")

    adm = (
        db.execute(
            select_admission_query(admission_id)
        )
        .unique()
        .scalar_one_or_none()
    )
    if not adm:
        raise NotFoundError("Admission record not found.", error_code="ADMISSION_NOT_FOUND")

    payload = build_lms_export_payload(adm)
    now = utc_now()

    if adm.lms_handoff_status in ("Not Prepared", "Ready for Handoff", "Failed"):
        adm.lms_handoff_status = "Exported"
        adm.lms_handoff_method = "manual_export"
    adm.updated_at = now

    db.add(
        LmsHandoffLog(
            admission_id=adm.id,
            user_id=user.id,
            action=f"exported_{fmt_clean}",
            status_after=adm.lms_handoff_status,
            details_json=json.dumps({"format": fmt_clean, "course_slug": payload["course"]["slug"]}),
            created_at=now,
        )
    )
    record_activity(
        db,
        lead_id=adm.lead_id,
        user_id=user.id,
        activity_type="lms_exported",
        summary=f"LMS handoff exported ({fmt_clean.upper()}) for {adm.admission_code}",
        metadata={"admission_id": adm.id, "format": fmt_clean},
    )
    db.commit()

    if fmt_clean == "json":
        content = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
        return f"{adm.admission_code}_lms_handoff.json", "application/json; charset=utf-8", content

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "admission_code",
            "admission_date",
            "full_name",
            "email",
            "phone",
            "status",
            "course_title",
            "course_slug",
            "notes",
        ]
    )
    writer.writerow(
        [
            payload["admission_code"],
            payload["admission_date"],
            payload["student"]["full_name"],
            payload["student"]["email"],
            payload["student"]["phone"],
            payload["student"]["status"],
            payload["course"]["title"],
            payload["course"]["slug"],
            payload["notes"],
        ]
    )
    return (
        f"{adm.admission_code}_lms_handoff.csv",
        "text/csv; charset=utf-8",
        output.getvalue().encode("utf-8-sig"),
    )


def select_admission_query(admission_id: int):
    from sqlalchemy import select

    return (
        select(Admission)
        .options(joinedload(Admission.course), joinedload(Admission.lead), joinedload(Admission.handoff_logs))
        .where(Admission.id == admission_id)
    )


def confirm_manual_lms_handoff(
    db: Session, admission_id: int, req: LmsManualConfirmRequest, user: User
) -> AdmissionResponse:
    """Confirm that staff created the student account manually in Nobeth LMS."""
    adm = db.get(Admission, admission_id)
    if not adm:
        raise NotFoundError("Admission record not found.", error_code="ADMISSION_NOT_FOUND")

    now = utc_now()
    adm.lms_handoff_status = "Manually Transferred"
    adm.lms_student_id = req.lms_student_id
    if req.lms_enrollment_id:
        adm.lms_enrollment_id = req.lms_enrollment_id
    adm.lms_handoff_method = "manual_confirmation"
    adm.lms_last_error = None
    adm.lms_synced_at = now
    adm.updated_at = now

    db.add(
        LmsHandoffLog(
            admission_id=adm.id,
            user_id=user.id,
            action="manual_confirmed",
            status_after="Manually Transferred",
            lms_student_ref=req.lms_student_id,
            details_json=json.dumps({"notes": req.notes, "lms_enrollment_id": req.lms_enrollment_id}),
            created_at=now,
        )
    )
    record_activity(
        db,
        lead_id=adm.lead_id,
        user_id=user.id,
        activity_type="lms_manual_confirmed",
        summary=f"Manual LMS transfer confirmed (Ref: {req.lms_student_id})",
        body=req.notes,
        metadata={"admission_id": adm.id, "lms_student_id": req.lms_student_id},
    )
    db.commit()
    return get_admission_detail(db, adm.id)


def _record_sync_failure(
    db: Session, adm: Admission, user: User, error_msg: str
) -> None:
    now = utc_now()
    safe_msg = error_msg[:480]
    adm.lms_handoff_status = "Failed"
    adm.lms_handoff_method = "api"
    adm.lms_last_error = safe_msg
    adm.updated_at = now

    db.add(
        LmsHandoffLog(
            admission_id=adm.id,
            user_id=user.id,
            action="api_sync_failed",
            status_after="Failed",
            error_message=safe_msg,
            created_at=now,
        )
    )
    record_activity(
        db,
        lead_id=adm.lead_id,
        user_id=user.id,
        activity_type="lms_sync_failed",
        summary=f"LMS API sync failed for {adm.admission_code}",
        body=safe_msg,
        metadata={"admission_id": adm.id},
    )
    db.commit()


def sync_admission_to_lms_api(
    db: Session,
    admission_id: int,
    user: User,
    *,
    client_factory: Optional[Callable[[], httpx.Client]] = None,
) -> AdmissionResponse:
    """
    Synchronize an admission to the verified Nobeth LMS FastAPI backend when LMS_INTEGRATION_ENABLED=true.
    Verified LMS endpoints used:
      1. POST /api/v1/auth/login -> sets nobeth_access_token HttpOnly cookie
      2. GET  /api/v1/mentor/courses?limit=100 -> resolves course_id by slug/title
      3. GET  /api/v1/mentor/students?search=<email>&limit=20 -> prevents duplicate student creation
      4. POST /api/v1/mentor/students -> creates student if missing
      5. POST /api/v1/mentor/students/{student_id}/enroll -> enrolls student (409 treated as already enrolled)
    """
    settings = get_settings()
    if not settings.lms_integration_enabled:
        raise ValidationError(
            "Live LMS API integration is disabled. Export the student record and confirm manual transfer instead.",
            error_code="LMS_NOT_ENABLED",
        )

    adm = db.execute(select_admission_query(admission_id)).unique().scalar_one_or_none()
    if not adm:
        raise NotFoundError("Admission record not found.", error_code="ADMISSION_NOT_FOUND")
    if adm.lms_handoff_status == "Synced" and adm.lms_student_id and adm.lms_enrollment_id:
        return get_admission_detail(db, adm.id)
    if not adm.email:
        raise ValidationError(
            "Student email address is required by Nobeth LMS before syncing. Update the lead email first.",
            error_code="EMAIL_REQUIRED_FOR_LMS",
        )

    base_url = settings.lms_api_base_url.rstrip("/")
    timeout = settings.lms_request_timeout_seconds

    def _default_client() -> httpx.Client:
        return httpx.Client(base_url=base_url, timeout=timeout)

    make_client = client_factory or _default_client
    student_email_norm = adm.email.strip().lower()
    course_slug = (adm.course.slug if adm.course else "").lower()
    course_title_norm = adm.course_name_snapshot.strip().lower()

    try:
        with make_client() as client:
            # 1. Authenticate mentor account on LMS
            login_resp = client.post(
                "/api/v1/auth/login",
                json={
                    "email": settings.lms_mentor_email.strip().lower(),
                    "password": settings.lms_mentor_password,
                },
            )
            if login_resp.status_code != 200:
                msg = f"LMS mentor authentication failed (HTTP {login_resp.status_code})."
                _record_sync_failure(db, adm, user, msg)
                raise ExternalServiceError(msg, error_code="LMS_AUTH_FAILED", status_code=502)

            # 2. Resolve LMS course ID
            courses_resp = client.get("/api/v1/mentor/courses", params={"limit": 100})
            if courses_resp.status_code != 200:
                msg = f"Failed to fetch LMS course catalog (HTTP {courses_resp.status_code})."
                _record_sync_failure(db, adm, user, msg)
                raise ExternalServiceError(msg, status_code=502)

            courses_data = (courses_resp.json() or {}).get("data") or []
            matched_course = next(
                (
                    c
                    for c in courses_data
                    if (c.get("slug") or "").lower() == course_slug
                    or (c.get("title") or "").strip().lower() == course_title_norm
                ),
                None,
            )
            if not matched_course or not matched_course.get("id"):
                msg = f"Course '{adm.course_name_snapshot}' was not found in Nobeth LMS."
                _record_sync_failure(db, adm, user, msg)
                raise ExternalServiceError(msg, error_code="LMS_COURSE_NOT_FOUND", status_code=422)

            lms_course_id = str(matched_course["id"])

            # 3. Check if student already exists in LMS (idempotency)
            search_resp = client.get(
                "/api/v1/mentor/students", params={"search": student_email_norm, "limit": 20}
            )
            if search_resp.status_code != 200:
                msg = f"Failed to search LMS students (HTTP {search_resp.status_code})."
                _record_sync_failure(db, adm, user, msg)
                raise ExternalServiceError(msg, status_code=502)

            students_data = (search_resp.json() or {}).get("data") or []
            existing_student = next(
                (
                    s
                    for s in students_data
                    if (s.get("email") or "").strip().lower() == student_email_norm
                ),
                None,
            )

            if existing_student and existing_student.get("id"):
                lms_student_id = str(existing_student["id"])
            else:
                # Create student using CreateStudentRequest contract; password is random temporary credential
                temp_password = f"Nb#{secrets.token_urlsafe(12)}9a"
                create_resp = client.post(
                    "/api/v1/mentor/students",
                    json={
                        "email": student_email_norm,
                        "full_name": adm.student_name,
                        "password": temp_password,
                        "phone": adm.phone_normalized,
                        "status": "active",
                    },
                )
                if create_resp.status_code not in (200, 201):
                    msg = f"Failed to create student in LMS (HTTP {create_resp.status_code})."
                    _record_sync_failure(db, adm, user, msg)
                    raise ExternalServiceError(msg, status_code=502)
                created_payload = (create_resp.json() or {}).get("data") or {}
                lms_student_id = str(created_payload.get("id") or "")
                if not lms_student_id:
                    msg = "LMS returned an invalid student creation response."
                    _record_sync_failure(db, adm, user, msg)
                    raise ExternalServiceError(msg, status_code=502)

            # 4. Enroll student in LMS course
            enroll_resp = client.post(
                f"/api/v1/mentor/students/{lms_student_id}/enroll",
                json={"course_id": lms_course_id},
            )
            if enroll_resp.status_code in (200, 201):
                enr_data = (enroll_resp.json() or {}).get("data") or {}
                lms_enrollment_id = str(enr_data.get("id") or "enrolled")
            elif enroll_resp.status_code == 409:
                lms_enrollment_id = "already-enrolled"
            else:
                msg = f"Failed to enroll student in LMS course (HTTP {enroll_resp.status_code})."
                _record_sync_failure(db, adm, user, msg)
                raise ExternalServiceError(msg, status_code=502)

    except ExternalServiceError:
        raise
    except httpx.TimeoutException as exc:
        msg = "Connection to Nobeth LMS timed out."
        logger.warning(f"LMS timeout for admission_id={adm.id}: {exc}")
        _record_sync_failure(db, adm, user, msg)
        raise ExternalServiceError(msg, error_code="LMS_TIMEOUT", status_code=504) from exc
    except httpx.RequestError as exc:
        msg = "Unable to connect to Nobeth LMS server."
        logger.warning(f"LMS network error for admission_id={adm.id}: {exc}")
        _record_sync_failure(db, adm, user, msg)
        raise ExternalServiceError(msg, error_code="LMS_UNREACHABLE", status_code=502) from exc
    except ValueError as exc:
        msg = "Nobeth LMS returned a malformed response."
        _record_sync_failure(db, adm, user, msg)
        raise ExternalServiceError(msg, error_code="LMS_INVALID_RESPONSE", status_code=502) from exc

    # Verified success!
    now = utc_now()
    adm.lms_handoff_status = "Synced"
    adm.lms_student_id = lms_student_id
    adm.lms_enrollment_id = lms_enrollment_id
    adm.lms_handoff_method = "api"
    adm.lms_last_error = None
    adm.lms_synced_at = now
    adm.updated_at = now

    db.add(
        LmsHandoffLog(
            admission_id=adm.id,
            user_id=user.id,
            action="api_sync_succeeded",
            status_after="Synced",
            lms_student_ref=lms_student_id,
            details_json=json.dumps({"lms_enrollment_id": lms_enrollment_id, "course_id": lms_course_id}),
            created_at=now,
        )
    )
    record_activity(
        db,
        lead_id=adm.lead_id,
        user_id=user.id,
        activity_type="lms_synced",
        summary=f"Synced admission {adm.admission_code} to Nobeth LMS",
        metadata={"lms_student_id": lms_student_id, "lms_enrollment_id": lms_enrollment_id},
    )
    db.commit()
    return get_admission_detail(db, adm.id)

