"""Cohort-accurate reporting tests including empty data, archived records, and date boundaries."""

from datetime import datetime, timezone
from fastapi.testclient import TestClient

from app.database.database import SessionLocal
from app.database.models import Lead


def test_reports_empty_and_populated_cohort_accuracy(auth_client: TestClient):
    # Empty state returns clean zeros and never NaN
    empty = auth_client.get("/api/reports/summary?period=all_time").json()
    assert empty["total_leads"] == 0
    assert empty["conversion_rate"] == 0.0
    assert empty["enrolled_leads"] == 0

    courses = auth_client.get("/api/courses").json()
    c1, c2 = courses[0], courses[1]

    l1 = auth_client.post(
        "/api/leads",
        json={"full_name": "Rep Lead 1", "phone": "9876510001", "course_id": c1["id"], "source": "Website"},
    ).json()
    l2 = auth_client.post(
        "/api/leads",
        json={"full_name": "Rep Lead 2", "phone": "9876510002", "course_id": c1["id"], "source": "Instagram"},
    ).json()
    l3 = auth_client.post(
        "/api/leads",
        json={"full_name": "Rep Lead 3", "phone": "9876510003", "course_id": c2["id"], "source": "Website"},
    ).json()

    # Convert l1 and archive l2 -> historical cohort keeps archived lead l2!
    auth_client.post(f"/api/leads/{l1['id']}/convert", json={})
    auth_client.post(f"/api/leads/{l2['id']}/archive", json={"reason": "Historical archive"})

    # Put l3 in previous month at IST boundary (Oct 31 2026 23:30 IST == Oct 31 18:00 UTC)
    db = SessionLocal()
    try:
        row = db.get(Lead, l3["id"])
        row.created_at = datetime(2026, 10, 31, 18, 0, tzinfo=timezone.utc)
        db.commit()
    finally:
        db.close()

    all_rep = auth_client.get("/api/reports/summary?period=all_time").json()
    assert all_rep["total_leads"] == 3
    assert all_rep["enrolled_leads"] == 1
    assert all_rep["archived_leads"] == 1
    assert all_rep["conversion_rate"] == 33.3

    # Custom date range covering only Oct 31 IST captures l3 only
    oct_rep = auth_client.get("/api/reports/summary?period=custom&start_date=2026-10-31&end_date=2026-10-31").json()
    assert oct_rep["total_leads"] == 1
    assert oct_rep["enrolled_leads"] == 0

    # Invalid custom range (start > end) rejected
    bad_rep = auth_client.get("/api/reports/summary?period=custom&start_date=2026-11-30&end_date=2026-11-01")
    assert bad_rep.status_code == 422

