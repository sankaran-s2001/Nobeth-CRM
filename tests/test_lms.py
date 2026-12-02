"""LMS handoff tests: manual CSV/JSON export, manual confirmation, and verified LMS API sync contract."""

import json
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
import httpx
import pytest

from app.config import get_settings
from app.database.database import SessionLocal
from app.database.models import User
from app.exceptions import ExternalServiceError, ValidationError
from app.services.lms_service import sync_admission_to_lms_api


def test_manual_lms_export_and_confirmation(auth_client: TestClient):
    courses = auth_client.get("/api/courses").json()
    lead = auth_client.post(
        "/api/leads",
        json={
            "full_name": "Manual LMS Student",
            "phone": "9876566677",
            "email": "manual.lms@example.com",
            "course_id": courses[0]["id"],
            "source": "Website",
        },
    ).json()
    adm = auth_client.post(f"/api/leads/{lead['id']}/convert", json={}).json()

    # Sync API blocked cleanly when disabled
    disabled_sync = auth_client.post(f"/api/admissions/{adm['id']}/lms-sync")
    assert disabled_sync.status_code == 422

    # Export JSON and CSV
    exp_json = auth_client.post(f"/api/admissions/{adm['id']}/lms-export?format=json")
    assert exp_json.status_code == 200
    exported = json.loads(exp_json.content.decode("utf-8"))
    assert exported["student"]["email"] == "manual.lms@example.com"
    assert exported["course"]["slug"] == courses[0]["slug"]

    exp_csv = auth_client.post(f"/api/admissions/{adm['id']}/lms-export?format=csv")
    assert exp_csv.status_code == 200
    assert "manual.lms@example.com" in exp_csv.content.decode("utf-8")

    # Confirm manual transfer
    conf = auth_client.post(
        f"/api/admissions/{adm['id']}/lms-manual-confirmation",
        json={"lms_student_id": "LMS-STU-991", "notes": "Created in mentor portal"},
    )
    assert conf.status_code == 200
    assert conf.json()["lms_handoff_status"] == "Manually Transferred"
    assert conf.json()["lms_student_id"] == "LMS-STU-991"


def test_verified_lms_api_sync_contract(auth_client: TestClient, monkeypatch: pytest.MonkeyPatch):
    """Test LMS API integration against an in-process ASGI mock matching the verified Nobeth LMS endpoints."""
    courses = auth_client.get("/api/courses").json()
    lead = auth_client.post(
        "/api/leads",
        json={
            "full_name": "API Sync Student",
            "phone": "9876577788",
            "email": "api.sync@example.com",
            "course_id": courses[0]["id"],
            "source": "Website",
        },
    ).json()
    adm = auth_client.post(f"/api/leads/{lead['id']}/convert", json={}).json()

    lms_app = FastAPI()
    created_students = []

    @lms_app.post("/api/v1/auth/login")
    async def lms_login(req: Request):
        body = await req.json()
        if body["email"] != "mentor@nobethanalytics.com" or body["password"] != "MentorPass1":
            return JSONResponse(status_code=401, content={"success": False, "message": "Invalid"})
        resp = JSONResponse({"success": True, "data": {"user": {"email": body["email"]}}})
        resp.set_cookie("nobeth_access_token", "valid-lms-jwt", httponly=True)
        return resp

    @lms_app.get("/api/v1/mentor/courses")
    async def lms_courses(req: Request):
        if req.cookies.get("nobeth_access_token") != "valid-lms-jwt":
            return JSONResponse(status_code=401, content={"success": False})
        return {"data": [{"id": "course-obj-1", "title": courses[0]["title"], "slug": courses[0]["slug"]}]}

    @lms_app.get("/api/v1/mentor/students")
    async def lms_students(search: str = ""):
        matches = [s for s in created_students if s["email"] == search]
        return {"data": matches}

    @lms_app.post("/api/v1/mentor/students")
    async def lms_create_student(req: Request):
        body = await req.json()
        stu = {"id": "stu-obj-101", "email": body["email"], "full_name": body["full_name"]}
        created_students.append(stu)
        return JSONResponse(status_code=201, content={"success": True, "data": stu})

    @lms_app.post("/api/v1/mentor/students/{student_id}/enroll")
    async def lms_enroll(student_id: str, req: Request):
        body = await req.json()
        return JSONResponse(
            status_code=201,
            content={"success": True, "data": {"id": "enr-obj-555", "student_id": student_id, "course_id": body["course_id"]}},
        )

    monkeypatch.setenv("LMS_INTEGRATION_ENABLED", "true")
    monkeypatch.setenv("LMS_API_BASE_URL", "http://lms.local")
    monkeypatch.setenv("LMS_MENTOR_EMAIL", "mentor@nobethanalytics.com")
    monkeypatch.setenv("LMS_MENTOR_PASSWORD", "MentorPass1")
    get_settings.cache_clear()

    db = SessionLocal()
    try:
        user = db.query(User).first()
        synced = sync_admission_to_lms_api(
            db,
            adm["id"],
            user,
            client_factory=lambda: TestClient(lms_app),
        )
        assert synced.lms_handoff_status == "Synced"
        assert synced.lms_student_id == "stu-obj-101"
        assert synced.lms_enrollment_id == "enr-obj-555"
        assert len(created_students) == 1

        # Test failed LMS credentials & timeout on a second admission
        lead_fail = auth_client.post(
            "/api/leads",
            json={
                "full_name": "API Fail Student",
                "phone": "9876577799",
                "email": "api.fail@example.com",
                "course_id": courses[0]["id"],
                "source": "Website",
            },
        ).json()
        adm_fail = auth_client.post(f"/api/leads/{lead_fail['id']}/convert", json={}).json()

        monkeypatch.setenv("LMS_MENTOR_PASSWORD", "WrongPassword")
        get_settings.cache_clear()
        with pytest.raises(ExternalServiceError):
            sync_admission_to_lms_api(
                db,
                adm_fail["id"],
                user,
                client_factory=lambda: TestClient(lms_app),
            )
        failed_detail = auth_client.get(f"/api/admissions/{adm_fail['id']}").json()
        assert failed_detail["lms_handoff_status"] == "Failed"
        assert "authentication failed" in failed_detail["lms_last_error"].lower()

        # Missing email rejected cleanly before calling LMS
        lead_no_email = auth_client.post(
            "/api/leads",
            json={
                "full_name": "No Email Student",
                "phone": "9876577700",
                "course_id": courses[0]["id"],
                "source": "Phone Call",
            },
        ).json()
        adm_no_email = auth_client.post(f"/api/leads/{lead_no_email['id']}/convert", json={}).json()
        with pytest.raises(ValidationError):
            sync_admission_to_lms_api(
                db,
                adm_no_email["id"],
                user,
                client_factory=lambda: TestClient(lms_app),
            )
    finally:
        db.close()
        get_settings.cache_clear()
