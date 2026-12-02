"""Public website enquiry security, consent, honeypot, idempotency, rate limit, and CORS tests."""

from fastapi.testclient import TestClient


def test_public_enquiry_validation_spam_and_privacy(client: TestClient, auth_client: TestClient):
    courses = client.get("/api/public/courses").json()["courses"]
    assert len(courses) == 6
    active_id = courses[0]["id"]

    # Missing consent blocked
    no_consent = client.post(
        "/api/public/enquiries",
        json={
            "full_name": "Arun Public",
            "phone": "9876543210",
            "course_id": active_id,
            "consent_given": False,
        },
    )
    assert no_consent.status_code == 422

    # Honeypot triggered blocked cleanly
    spam = client.post(
        "/api/public/enquiries",
        json={
            "full_name": "Bot User",
            "phone": "9876543210",
            "course_id": active_id,
            "consent_given": True,
            "website_url": "https://spam.example.com",
        },
    )
    assert spam.status_code == 422
    assert auth_client.get("/api/leads").json()["pagination"]["total"] == 0

    # Valid submission with idempotency key -> retries do not create duplicates, no PII leaked in response
    payload = {
        "full_name": "Arun Enquiry",
        "phone": "9876543210",
        "email": "arun.enq@example.com",
        "course_id": active_id,
        "message": "Please call after 5 PM.",
        "consent_given": True,
        "idempotency_key": "enq-key-1",
    }
    ok1 = client.post("/api/public/enquiries", json=payload)
    ok2 = client.post("/api/public/enquiries", json=payload)
    assert ok1.status_code == 201 and ok2.status_code == 201
    assert ok1.json() == {"success": True, "message": "Thank you for your enquiry. Our team will contact you."}
    assert "9876543210" not in ok1.text
    assert auth_client.get("/api/leads").json()["pagination"]["total"] == 1

    # Different idempotency key with same phone flags potential duplicate without dropping enquiry
    payload_dup = dict(payload, full_name="Arun Brother", idempotency_key="enq-key-2")
    ok3 = client.post("/api/public/enquiries", json=payload_dup)
    assert ok3.status_code == 201
    leads = auth_client.get("/api/leads").json()["items"]
    assert len(leads) == 2
    assert any(l["duplicate_resolution_status"] == "unresolved" for l in leads)


def test_public_enquiry_inactive_course_cors_oversized_and_ratelimit(client: TestClient, auth_client: TestClient):
    courses = auth_client.get("/api/courses").json()
    target = courses[0]

    # Deactivate course
    auth_client.patch(f"/api/courses/{target['id']}", json={"is_active": False})
    r_inact = client.post(
        "/api/public/enquiries",
        json={"full_name": "Inactive Test", "phone": "9876540001", "course_id": target["id"], "consent_given": True},
    )
    assert r_inact.status_code == 422

    active_id = courses[1]["id"]

    # Unapproved cross-origin rejected
    bad_cors = client.post(
        "/api/public/enquiries",
        headers={"Origin": "https://untrusted.example.com"},
        json={"full_name": "Cors Bad", "phone": "9876540002", "course_id": active_id, "consent_given": True},
    )
    assert bad_cors.status_code == 403

    # Approved cross-origin allowed with explicit origin (never '*')
    good_cors = client.post(
        "/api/public/enquiries",
        headers={"Origin": "https://nobethanalytics.com"},
        json={"full_name": "Cors Good", "phone": "9876540003", "course_id": active_id, "consent_given": True},
    )
    assert good_cors.status_code == 201
    assert good_cors.headers.get("access-control-allow-origin") == "https://nobethanalytics.com"
    assert good_cors.headers.get("access-control-allow-credentials") is None

    # Oversized payload (> 2 MB) rejected with 413
    huge_msg = "x" * (2 * 1024 * 1024 + 500)
    oversized = client.post(
        "/api/public/enquiries",
        content=huge_msg,
        headers={"Content-Type": "application/json"},
    )
    assert oversized.status_code == 413

    # Rate limit enforcement (15/minute configured in fixture)
    last_status = 201
    for idx in range(20):
        resp = client.post(
            "/api/public/enquiries",
            json={
                "full_name": f"Rate Test {idx}",
                "phone": f"9876501{idx:03d}",
                "course_id": active_id,
                "consent_given": True,
            },
        )
        last_status = resp.status_code
        if last_status == 429:
            break
    assert last_status == 429

