"""Complete Section 40 End-to-End Acceptance Scenario Test."""

from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient

from app.database.database import reset_engine


def test_complete_end_to_end_enquiry_to_lms_handoff(client: TestClient, isolated_env):
    # 1. Public visitor opens /enquiry and submits valid test enquiry
    enq_page = client.get("/enquiry")
    assert enq_page.status_code == 200
    assert "Nobeth Analytics" in enq_page.text

    courses = client.get("/api/public/courses").json()["courses"]
    python_course = next(c for c in courses if "Python" in c["title"])

    enq_resp = client.post(
        "/api/public/enquiries",
        json={
            "full_name": "Arun E2E Acceptance",
            "phone": "9876543210",
            "email": "arun.e2e@example.com",
            "course_id": python_course["id"],
            "message": "Looking for weekday batch details.",
            "consent_given": True,
            "idempotency_key": "e2e-arun-001",
        },
    )
    assert enq_resp.status_code == 201
    assert "Thank you for your enquiry" in enq_resp.json()["message"]

    # 2. Staff logs into CRM
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@nobethanalytics.com", "password": "Password123"},
    )
    assert login.status_code == 200
    client.headers.update({"X-CSRF-Token": login.json()["csrf_token"]})

    # 3. Dashboard reflects 1 lead and Recent Leads lists Arun
    summary = client.get("/api/dashboard/summary").json()
    assert summary["total_leads"] == 1
    recent = client.get("/api/dashboard/recent-leads").json()["items"]
    assert len(recent) == 1
    lead_id = recent[0]["id"]
    assert recent[0]["full_name"] == "Arun E2E Acceptance"

    # 4. Edit one valid field and verify persistence
    upd = client.patch(f"/api/leads/{lead_id}", json={"preferred_contact_time": "Morning 10 AM"})
    assert upd.status_code == 200
    assert client.get(f"/api/leads/{lead_id}").json()["preferred_contact_time"] == "Morning 10 AM"

    # 5. Add a note & verify timeline
    note = client.post(f"/api/leads/{lead_id}/notes", json={"body": "Needs 2 days to decide."})
    assert note.status_code == 201

    # 6. Log manual call & schedule follow-up
    call = client.post(
        f"/api/leads/{lead_id}/calls",
        json={"outcome": "Answered", "notes": "Explained 12-week syllabus."},
    )
    assert call.status_code == 201
    assert client.get(f"/api/leads/{lead_id}").json()["status"] == "Contacted"

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    fu = client.post(
        "/api/follow-ups",
        json={"lead_id": lead_id, "title": "Confirm enrollment", "due_date": today_str, "due_time": "23:50"},
    ).json()
    assert client.get("/api/dashboard/summary").json()["followups_due"] == 1

    # Complete first follow-up, then schedule a second pending one to test auto-close on conversion
    assert client.post(f"/api/follow-ups/{fu['id']}/complete").status_code == 200
    tomorrow_str = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%d")
    fu2 = client.post(
        "/api/follow-ups",
        json={"lead_id": lead_id, "title": "Final fee confirmation", "due_date": tomorrow_str, "due_time": "11:00"},
    ).json()

    # 7. Mark Interested, then convert to admission
    client.post(f"/api/leads/{lead_id}/status", json={"status": "Interested"})
    conv = client.post(f"/api/leads/{lead_id}/convert", json={"notes": "Confirmed batch"})
    assert conv.status_code == 201
    adm = conv.json()
    assert adm["lms_handoff_status"] == "Ready for Handoff"
    assert client.get(f"/api/leads/{lead_id}").json()["status"] == "Enrolled"

    # Duplicate conversion prevented & pending follow-up closed
    assert client.post(f"/api/leads/{lead_id}/convert", json={}).status_code == 409
    fus_after = client.get(f"/api/follow-ups?lead_id={lead_id}").json()["items"]
    fu2_row = next(x for x in fus_after if x["id"] == fu2["id"])
    assert fu2_row["status"] == "Cancelled"

    # 8. Export LMS handoff data & confirm manual transfer
    exp = client.post(f"/api/admissions/{adm['id']}/lms-export?format=csv")
    assert exp.status_code == 200
    conf = client.post(
        f"/api/admissions/{adm['id']}/lms-manual-confirmation",
        json={"lms_student_id": "LMS-ARUN-01"},
    )
    assert conf.status_code == 200
    assert conf.json()["lms_handoff_status"] == "Manually Transferred"

    # 9. Verify reports reflect 1 enrolled out of 1 lead = 100.0%
    rep = client.get("/api/reports/summary?period=all_time").json()
    assert rep["total_leads"] == 1
    assert rep["enrolled_leads"] == 1
    assert rep["conversion_rate"] == 100.0

    # 10. Simulate application restart by disposing SQLite engine & re-querying
    reset_engine()
    persisted = client.get(f"/api/admissions/{adm['id']}").json()
    assert persisted["student_name"] == "Arun E2E Acceptance"
    assert persisted["lms_student_id"] == "LMS-ARUN-01"

