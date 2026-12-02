"""Authentication, CSRF, rate limiting, and session invalidation tests."""

from fastapi.testclient import TestClient
import pytest

from app.config import Settings


def test_private_routes_require_authentication(client: TestClient):
    for endpoint in ["/api/leads", "/api/dashboard/summary", "/api/admissions", "/api/settings/info"]:
        assert client.get(endpoint).status_code == 401

    for page in ["/dashboard", "/leads", "/follow-ups", "/admissions", "/reports", "/settings"]:
        resp = client.get(page, follow_redirects=False)
        assert resp.status_code == 302
        assert "/login" in resp.headers["location"]


def test_login_generic_error_and_rate_limiting(client: TestClient):
    r1 = client.post("/api/auth/login", json={"email": "unknown@nobethanalytics.com", "password": "WrongPassword1"})
    r2 = client.post("/api/auth/login", json={"email": "admin@nobethanalytics.com", "password": "WrongPassword1"})
    assert r1.status_code == 401
    assert r2.status_code == 401
    assert r1.json()["message"] == r2.json()["message"]

    # Trigger 5th failed attempt for admin email -> next attempt rate-limited (429)
    for _ in range(4):
        client.post("/api/auth/login", json={"email": "admin@nobethanalytics.com", "password": "WrongPassword1"})

    r_limited = client.post("/api/auth/login", json={"email": "admin@nobethanalytics.com", "password": "Password123"})
    assert r_limited.status_code == 429
    assert "Retry-After" in r_limited.headers


def test_csrf_protection_and_logout(isolated_env):
    with TestClient(isolated_env["app"]) as c:
        login = c.post("/api/auth/login", json={"email": "admin@nobethanalytics.com", "password": "Password123"})
        assert login.status_code == 200
        csrf = login.json()["csrf_token"]

        courses = c.get("/api/courses").json()
        # Missing CSRF header blocked
        no_csrf = c.post(
            "/api/leads",
            json={"full_name": "No CSRF", "phone": "9876543210", "course_id": courses[0]["id"], "source": "Website"},
        )
        assert no_csrf.status_code == 403

        # Wrong CSRF header blocked
        bad_csrf = c.post(
            "/api/leads",
            headers={"X-CSRF-Token": "tampered-token"},
            json={"full_name": "Bad CSRF", "phone": "9876543210", "course_id": courses[0]["id"], "source": "Website"},
        )
        assert bad_csrf.status_code == 403

        # Valid CSRF succeeds
        ok_resp = c.post(
            "/api/leads",
            headers={"X-CSRF-Token": csrf},
            json={"full_name": "Valid CSRF", "phone": "9876543210", "course_id": courses[0]["id"], "source": "Website"},
        )
        assert ok_resp.status_code == 201

        # Logout clears session cookie
        out = c.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
        assert out.status_code == 200
        assert c.get("/api/auth/me").status_code == 401


def test_password_change_invalidates_other_sessions(isolated_env):
    with TestClient(isolated_env["app"]) as client_a, TestClient(isolated_env["app"]) as client_b:
        la = client_a.post("/api/auth/login", json={"email": "admin@nobethanalytics.com", "password": "Password123"})
        lb = client_b.post("/api/auth/login", json={"email": "admin@nobethanalytics.com", "password": "Password123"})
        assert la.status_code == 200 and lb.status_code == 200
        csrf_a = la.json()["csrf_token"]

        chg = client_a.post(
            "/api/auth/change-password",
            headers={"X-CSRF-Token": csrf_a},
            json={
                "current_password": "Password123",
                "new_password": "NewSecurePassword9",
                "confirm_password": "NewSecurePassword9",
            },
        )
        assert chg.status_code == 200

        # Client A stays authenticated with refreshed session; Client B's older token_version is now invalid!
        assert client_a.get("/api/auth/me").status_code == 200
        assert client_b.get("/api/auth/me").status_code == 401


def test_production_config_requires_strong_secret():
    with pytest.raises(ValueError):
        Settings(app_env="production", debug=False, session_secret_key="short")
    prod = Settings(app_env="production", debug=False, session_secret_key="x" * 40)
    assert prod.use_secure_cookies is True

