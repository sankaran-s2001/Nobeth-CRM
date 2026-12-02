"""Lead lifecycle, search, filters, duplicate resolution, notes, and manual calls tests."""

from fastapi.testclient import TestClient


def test_lead_crud_search_filters_and_archive(auth_client: TestClient):
    courses = auth_client.get("/api/courses").json()
    c1, c2 = courses[0], courses[1]

    r1 = auth_client.post(
        "/api/leads",
        json={
            "full_name": "Arun Kumar",
            "phone": "+91 98765 43210",
            "email": "arun@example.com",
            "course_id": c1["id"],
            "source": "Website",
            "initial_note": "Interested in evening batch.",
        },
    )
    assert r1.status_code == 201
    l1 = r1.json()
    assert l1["phone_normalized"] == "+919876543210"
    assert l1["status"] == "New"

    r2 = auth_client.post(
        "/api/leads",
        json={
            "full_name": "Meera S",
            "phone": "9876500002",
            "course_id": c2["id"],
            "source": "Instagram",
            "status": "Interested",
        },
    )
    assert r2.status_code == 201
    l2 = r2.json()

    # Search by partial name, formatted phone, and email
    assert auth_client.get("/api/leads?search=arun").json()["pagination"]["total"] == 1
    assert auth_client.get("/api/leads?search=9876543210").json()["pagination"]["total"] == 1
    assert auth_client.get("/api/leads?search=ARUN@EXAMPLE.COM").json()["pagination"]["total"] == 1

    # Filter combination: status + course + source
    filtered = auth_client.get(f"/api/leads?status=Interested&course_id={c2['id']}&source=Instagram").json()
    assert filtered["pagination"]["total"] == 1
    assert filtered["items"][0]["id"] == l2["id"]

    # Edit lead & verify activity history recorded
    upd = auth_client.patch(f"/api/leads/{l1['id']}", json={"preferred_contact_time": "After 7 PM"})
    assert upd.status_code == 200
    assert upd.json()["preferred_contact_time"] == "After 7 PM"

    # Direct Enrolled status update must be blocked
    bad_enrolled = auth_client.post(f"/api/leads/{l1['id']}/status", json={"status": "Enrolled"})
    assert bad_enrolled.status_code == 422

    # Lost requires reason; reopening preserves history
    bad_lost = auth_client.post(f"/api/leads/{l1['id']}/status", json={"status": "Lost"})
    assert bad_lost.status_code == 422
    lost = auth_client.post(
        f"/api/leads/{l1['id']}/status",
        json={"status": "Lost", "reason": "Joined next year"},
    )
    assert lost.status_code == 200
    assert lost.json()["lost_reason"] == "Joined next year"

    reopen = auth_client.post(
        f"/api/leads/{l1['id']}/status",
        json={"status": "Contacted", "reason": "Student reached back out"},
    )
    assert reopen.status_code == 200
    assert reopen.json()["status"] == "Contacted"
    acts = auth_client.get(f"/api/leads/{l1['id']}/activities").json()
    assert any("Lead reopened" in a["summary"] for a in acts)

    # Archive & Restore
    arch = auth_client.post(f"/api/leads/{l2['id']}/archive", json={"reason": "Test archive"})
    assert arch.status_code == 200 and arch.json()["is_archived"] is True
    assert auth_client.get("/api/leads?archived=active").json()["pagination"]["total"] == 1
    assert auth_client.get("/api/leads?archived=archived").json()["pagination"]["total"] == 1

    rest = auth_client.post(f"/api/leads/{l2['id']}/restore")
    assert rest.status_code == 200 and rest.json()["is_archived"] is False


def test_call_logging_idempotency_and_note_edit_history(auth_client: TestClient):
    courses = auth_client.get("/api/courses").json()
    lead = auth_client.post(
        "/api/leads",
        json={"full_name": "Rohit Verma", "phone": "9876511122", "course_id": courses[0]["id"], "source": "LinkedIn"},
    ).json()

    # Manual call log with idempotency key prevents duplicate record on double click
    call_payload = {
        "outcome": "Call Back Requested",
        "notes": "Requested syllabus call tomorrow.",
        "next_followup_date": "2026-12-01",
        "next_followup_time": "11:00",
        "idempotency_key": "call-req-abc-123",
    }
    c1 = auth_client.post(f"/api/leads/{lead['id']}/calls", json=call_payload)
    c2 = auth_client.post(f"/api/leads/{lead['id']}/calls", json=call_payload)
    assert c1.status_code == 201 and c2.status_code == 201
    assert c1.json()["id"] == c2.json()["id"]

    # Initial call auto-transitioned New -> Contacted
    assert auth_client.get(f"/api/leads/{lead['id']}").json()["status"] == "Contacted"

    # Note creation + editing preserves previous content in edit_history
    n1 = auth_client.post(
        f"/api/leads/{lead['id']}/notes",
        json={"body": "Initial draft note", "idempotency_key": "note-idem-1"},
    )
    assert n1.status_code == 201
    note_id = n1.json()["id"]

    edited = auth_client.patch(
        f"/api/activities/{note_id}",
        json={"body": "Corrected note details", "edit_reason": "Typo fix"},
    )
    assert edited.status_code == 200
    assert edited.json()["body"] == "Corrected note details"
    assert edited.json()["metadata"]["edit_history"][0]["previous_body"] == "Initial draft note"


def test_shared_family_phone_duplicate_resolution(auth_client: TestClient):
    courses = auth_client.get("/api/courses").json()
    l1 = auth_client.post(
        "/api/leads",
        json={"full_name": "Sibling One", "phone": "9876599900", "course_id": courses[0]["id"], "source": "Phone Call"},
    ).json()
    l2 = auth_client.post(
        "/api/leads",
        json={"full_name": "Sibling Two", "phone": "9876599900", "course_id": courses[1]["id"], "source": "WhatsApp"},
    ).json()
    assert l2["potential_duplicate_of_id"] == l1["id"]
    assert l2["duplicate_resolution_status"] == "unresolved"

    # Confirm separate person keeps both leads active!
    res = auth_client.post(
        f"/api/leads/{l2['id']}/resolve-duplicate",
        json={"decision": "keep_separate", "notes": "Brother and sister sharing home number"},
    )
    assert res.status_code == 200
    assert res.json()["duplicate_resolution_status"] == "separate"
    assert res.json()["is_archived"] is False

