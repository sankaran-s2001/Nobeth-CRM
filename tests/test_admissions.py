"""Transactional admission conversion, rollback, and duplicate admission prevention tests."""

from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
import pytest

from app.services import admission_service


def test_admission_conversion_and_duplicate_prevention(auth_client: TestClient):
    courses = auth_client.get("/api/courses").json()
    lead = auth_client.post(
        "/api/leads",
        json={
            "full_name": "Arun Admission",
            "phone": "9876544455",
            "email": "arun.adm@example.com",
            "course_id": courses[0]["id"],
            "source": "Website",
            "status": "Interested",
        },
    ).json()

    tomorrow = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%d")
    auth_client.post(
        "/api/follow-ups",
        json={"lead_id": lead["id"], "title": "Confirm admission", "due_date": tomorrow, "due_time": "10:00"},
    )

    conv = auth_client.post(
        f"/api/leads/{lead['id']}/convert",
        json={"course_id": courses[0]["id"], "notes": "Confirmed weekend cohort"},
    )
    assert conv.status_code == 201
    adm = conv.json()
    assert adm["admission_code"].startswith("ADM-")
    assert adm["lms_handoff_status"] == "Ready for Handoff"

    # Lead is Enrolled and pending follow-ups were auto-closed
    updated_lead = auth_client.get(f"/api/leads/{lead['id']}").json()
    assert updated_lead["status"] == "Enrolled"
    assert updated_lead["admission_id"] == adm["id"]
    fus = auth_client.get(f"/api/follow-ups?lead_id={lead['id']}").json()["items"]
    assert all(f["status"] == "Cancelled" for f in fus)

    # Duplicate conversion prevented
    dup_conv = auth_client.post(f"/api/leads/{lead['id']}/convert", json={})
    assert dup_conv.status_code == 409

    # Archiving enrolled lead preserves admission record!
    auth_client.post(f"/api/leads/{lead['id']}/archive", json={"reason": "Clean active view"})
    adms = auth_client.get("/api/admissions").json()["items"]
    assert len(adms) == 1
    assert adms[0]["id"] == adm["id"]


def test_admission_conversion_rollback_on_failure(isolated_env, monkeypatch: pytest.MonkeyPatch):
    with TestClient(isolated_env["app"], raise_server_exceptions=False) as c:
        login = c.post(
            "/api/auth/login",
            json={"email": "admin@nobethanalytics.com", "password": "Password123"},
        )
        c.headers.update({"X-CSRF-Token": login.json()["csrf_token"]})

        courses = c.get("/api/courses").json()
        lead = c.post(
            "/api/leads",
            json={"full_name": "Rollback Test", "phone": "9876555566", "course_id": courses[0]["id"], "source": "Walk-in"},
        ).json()

        def _boom(*args, **kwargs):
            raise RuntimeError("Simulated transaction failure")

        monkeypatch.setattr(admission_service, "close_pending_followups_for_lead", _boom)

        resp = c.post(f"/api/leads/{lead['id']}/convert", json={})
        assert resp.status_code == 500

        # Transaction rolled back: lead must NOT be Enrolled and no Admission record created!
        check_lead = c.get(f"/api/leads/{lead['id']}").json()
        assert check_lead["status"] == "New"
        assert c.get("/api/admissions").json()["pagination"]["total"] == 0
