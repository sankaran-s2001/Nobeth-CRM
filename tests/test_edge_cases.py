"""Settings, course lifecycle protection, backup download security, and page rendering tests."""

from fastapi.testclient import TestClient


def test_settings_courses_backup_and_html_pages(client: TestClient, auth_client: TestClient):
    # Public pages render cleanly
    assert client.get("/login").status_code == 200
    assert client.get("/enquiry").status_code == 200
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/api/ready").json()["database"] == "ok"

    # Authenticated pages render cleanly
    for path in ["/dashboard", "/leads", "/follow-ups", "/admissions", "/reports", "/settings"]:
        resp = auth_client.get(path)
        assert resp.status_code == 200
        assert "Nobeth Analytics" in resp.text

    # Add course, update course, deactivate/reactivate
    created = auth_client.post(
        "/api/courses",
        json={"title": "Applied Time Series", "duration_text": "6 weeks", "level": "intermediate"},
    )
    assert created.status_code == 201
    cid = created.json()["id"]

    lead = auth_client.post(
        "/api/leads",
        json={"full_name": "Course History Lead", "phone": "9876588899", "course_id": cid, "source": "Website"},
    ).json()
    auth_client.post(f"/api/leads/{lead['id']}/convert", json={})

    deact = auth_client.patch(f"/api/courses/{cid}", json={"is_active": False})
    assert deact.status_code == 200 and deact.json()["is_active"] is False

    # Deactivated course is excluded from public courses, but preserved on existing lead/admission!
    pub_ids = [c["id"] for c in client.get("/api/public/courses").json()["courses"]]
    assert cid not in pub_ids
    assert auth_client.get(f"/api/leads/{lead['id']}").json()["course_title"] == "Applied Time Series"
    assert auth_client.get("/api/admissions").json()["items"][0]["course_title"] == "Applied Time Series"

    # Create backup via API and verify download + path traversal protection
    bak = auth_client.post("/api/settings/backup")
    assert bak.status_code == 200
    filename = bak.json()["filename"]

    dl = auth_client.get(f"/api/settings/backups/{filename}")
    assert dl.status_code == 200
    assert dl.content.startswith(b"SQLite format 3")

    traversal = auth_client.get("/api/settings/backups/..%2Fnobeth_crm.db")
    assert traversal.status_code in (400, 404, 422)

    # Verify private data directory is never served via /static
    assert client.get("/static/../data/test_crm.db").status_code in (404, 400)

