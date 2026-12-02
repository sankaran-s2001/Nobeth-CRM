"""Follow-up lifecycle, overdue computation, completion idempotency, and auto-close tests."""

from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient


def test_followup_lifecycle_and_dashboard_due_counts(auth_client: TestClient):
    courses = auth_client.get("/api/courses").json()
    lead = auth_client.post(
        "/api/leads",
        json={"full_name": "Divya R", "phone": "9876522233", "course_id": courses[0]["id"], "source": "Website"},
    ).json()

    # Create a past-due follow-up
    yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    fu_past = auth_client.post(
        "/api/follow-ups",
        json={"lead_id": lead["id"], "title": "Overdue check-in", "due_date": yesterday, "due_time": "09:00"},
    )
    assert fu_past.status_code == 201
    assert fu_past.json()["is_overdue"] is True
    assert fu_past.json()["bucket"] == "overdue"

    # Dashboard summary counts overdue follow-up
    assert auth_client.get("/api/dashboard/summary").json()["followups_due"] == 1

    # Reschedule to future date
    next_week = (datetime.now(timezone.utc) + timedelta(days=7)).strftime("%Y-%m-%d")
    resched = auth_client.patch(
        f"/api/follow-ups/{fu_past.json()['id']}",
        json={"due_date": next_week, "due_time": "14:30"},
    )
    assert resched.status_code == 200
    assert resched.json()["bucket"] == "upcoming"
    assert auth_client.get("/api/dashboard/summary").json()["followups_due"] == 0

    # Complete follow-up once; second completion returns 409 Conflict
    comp = auth_client.post(f"/api/follow-ups/{fu_past.json()['id']}/complete")
    assert comp.status_code == 200
    assert comp.json()["status"] == "Completed"

    comp_again = auth_client.post(f"/api/follow-ups/{fu_past.json()['id']}/complete")
    assert comp_again.status_code == 409

    # Create another follow-up and cancel it with reason
    fu2 = auth_client.post(
        "/api/follow-ups",
        json={"lead_id": lead["id"], "title": "Second call", "due_date": next_week, "due_time": "16:00"},
    ).json()
    cancel = auth_client.post(f"/api/follow-ups/{fu2['id']}/cancel", json={"reason": "Call already covered"})
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "Cancelled"


def test_lost_lead_closes_pending_followups_and_reopen_allows_new(auth_client: TestClient):
    courses = auth_client.get("/api/courses").json()
    lead = auth_client.post(
        "/api/leads",
        json={"full_name": "Karthik B", "phone": "9876533344", "course_id": courses[0]["id"], "source": "Referral"},
    ).json()

    tomorrow = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%d")
    fu = auth_client.post(
        "/api/follow-ups",
        json={"lead_id": lead["id"], "title": "Decision call", "due_date": tomorrow, "due_time": "11:00"},
    ).json()

    lost = auth_client.post(
        f"/api/leads/{lead['id']}/status",
        json={"status": "Lost", "reason": "Budget mismatch"},
    )
    assert lost.status_code == 200

    # Pending follow-up was auto-closed
    fus = auth_client.get(f"/api/follow-ups?lead_id={lead['id']}").json()["items"]
    assert fus[0]["id"] == fu["id"]
    assert fus[0]["status"] == "Cancelled"

    # Cannot schedule follow-up while Lost
    blocked_fu = auth_client.post(
        "/api/follow-ups",
        json={"lead_id": lead["id"], "title": "Attempt", "due_date": tomorrow, "due_time": "11:00"},
    )
    assert blocked_fu.status_code == 409

    # Reopen lead -> can schedule again
    auth_client.post(f"/api/leads/{lead['id']}/status", json={"status": "Interested", "reason": "Re-enquired"})
    fu_new = auth_client.post(
        "/api/follow-ups",
        json={"lead_id": lead["id"], "title": "Follow-up after reopen", "due_date": tomorrow, "due_time": "11:00"},
    )
    assert fu_new.status_code == 201

