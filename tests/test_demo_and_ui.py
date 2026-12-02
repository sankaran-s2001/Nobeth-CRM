"""Tests for isolated demo seeding, branding assets, safety guards, and cross-screen consistency."""

from pathlib import Path
from fastapi.testclient import TestClient
import pytest

from app.config import PROJECT_ROOT, Settings, get_settings
from app.database.database import SessionLocal, reset_engine
from app.database.demo_seed import (
    DEMO_ADMIN_EMAIL,
    DEMO_ADMIN_PASSWORD,
    seed_demo_database,
    seed_primary_if_empty,
)
from app.database.models import Activity, Admission, Course, FollowUp, Lead
from app.exceptions import ValidationError
from app.main import create_app


def test_demo_mode_blocked_in_production():
    with pytest.raises(ValueError):
        Settings(
            app_env="production",
            debug=False,
            demo_mode=True,
            session_secret_key="x" * 40,
        )


def test_demo_seeder_refuses_production_db_path():
    with pytest.raises(ValidationError):
        seed_demo_database(demo_db_path=PROJECT_ROOT / "data" / "nobeth_crm.db")


def test_demo_seed_counts_idempotency_and_cross_screen_consistency(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    demo_db = tmp_path / "demo" / "nobeth_crm_demo.db"

    res1 = seed_demo_database(demo_db_path=demo_db, reset=False)
    assert res1["seeded"] is True
    assert res1["leads"] == 20
    assert res1["courses"] == 6
    assert res1["follow_ups"] == 20
    assert res1["admissions"] == 5
    assert res1["activities"] > 60

    # Idempotent second run does not duplicate records
    res2 = seed_demo_database(demo_db_path=demo_db, reset=False)
    assert res2["seeded"] is False
    assert res2["leads"] == 20
    assert res2["admissions"] == 5

    # Explicit reset rebuilds cleanly
    res3 = seed_demo_database(demo_db_path=demo_db, reset=True)
    assert res3["seeded"] is True
    assert res3["leads"] == 20

    # Point test app to the isolated demo database in DEMO_MODE=true
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("DATA_DIR", str(demo_db.parent))
    monkeypatch.setenv("DATABASE_PATH", str(demo_db))
    monkeypatch.setenv("BACKUP_DIR", str(demo_db.parent / "backups"))
    monkeypatch.setenv("SESSION_SECRET_KEY", "demo-test-secret-key-at-least-32-chars-long")
    get_settings.cache_clear()
    reset_engine()

    try:
        db = SessionLocal()
        try:
            statuses = [r[0] for r in db.query(Lead.status).all()]
            assert statuses.count("New") == 3
            assert statuses.count("Contacted") == 5
            assert statuses.count("Interested") == 4
            assert statuses.count("Enrolled") == 5
            assert statuses.count("Lost") == 3

            sources = {r[0] for r in db.query(Lead.source).all()}
            assert sources == {"Website", "Instagram", "LinkedIn", "WhatsApp", "Referral", "Phone Call", "Walk-in"}

            # No open pending follow-ups on Enrolled or Lost leads
            bad_pending = (
                db.query(FollowUp)
                .join(Lead, FollowUp.lead_id == Lead.id)
                .filter(FollowUp.status == "Pending", Lead.status.in_(["Enrolled", "Lost"]))
                .count()
            )
            assert bad_pending == 0
        finally:
            db.close()

        app = create_app()
        with TestClient(app) as c:
            # Login page shows demo notice & original logo
            login_html = c.get("/login").text
            assert "DEMO DATA - For review and testing only" in login_html
            assert "/static/assets/nobeth-logo-dark.png" in login_html

            login = c.post(
                "/api/auth/login",
                json={"email": DEMO_ADMIN_EMAIL, "password": DEMO_ADMIN_PASSWORD},
            )
            assert login.status_code == 200
            c.headers.update({"X-CSRF-Token": login.json()["csrf_token"]})

            # Verify Dashboard, Follow-ups, Admissions, Reports, Settings consistency
            dash = c.get("/api/dashboard/summary").json()
            assert dash["total_leads"] == 20
            assert dash["enrolled"] == 5
            assert dash["followups_due"] == 8  # 4 overdue + 4 due today

            fus = c.get("/api/follow-ups").json()
            assert fus["counts"]["overdue"] == 4
            assert fus["counts"]["due_today"] == 4
            assert fus["counts"]["upcoming"] == 6
            assert fus["counts"]["completed"] == 4
            assert fus["counts"]["cancelled"] == 2

            adms = c.get("/api/admissions").json()
            assert adms["pagination"]["total"] == 5

            rep_all = c.get("/api/reports/summary?period=all_time").json()
            assert rep_all["total_leads"] == 20
            assert rep_all["enrolled_leads"] == 5

            settings_info = c.get("/api/settings/info").json()
            assert settings_info["demo_mode"] is True
            assert "nobeth_crm_demo.db" in settings_info["database_path"]

            # Settings HTML never pre-populates password fields
            settings_html = c.get("/settings").text
            assert 'id="currPwd" class="input" type="password" value=""' in settings_html

            # Brand title lockup present on Login & Dashboard
            assert "Nobeth Analytics" in login_html
            assert "CRM" in login_html
            dash_html = c.get("/dashboard").text
            assert "Nobeth Analytics" in dash_html

            # Cross-screen interaction: add lead -> add note -> schedule & complete follow-up -> convert lead
            courses = c.get("/api/courses").json()
            new_lead = c.post(
                "/api/leads",
                json={
                    "full_name": "Cross Screen Demo Student",
                    "phone": "9000099988",
                    "email": "cross.screen@example.com",
                    "course_id": courses[0]["id"],
                    "source": "Website",
                    "status": "Interested",
                },
            ).json()

            assert c.get("/api/dashboard/summary").json()["total_leads"] == 21
            assert c.post(f"/api/leads/{new_lead['id']}/notes", json={"body": "Verified cross-screen note"}).status_code == 201

            conv = c.post(f"/api/leads/{new_lead['id']}/convert", json={"notes": "Demo conversion check"})
            assert conv.status_code == 201
            assert c.get("/api/dashboard/summary").json()["enrolled"] == 6
            assert c.get("/api/admissions").json()["pagination"]["total"] == 6
            assert c.get("/api/reports/summary?period=all_time").json()["enrolled_leads"] == 6
    finally:
        reset_engine()
        get_settings.cache_clear()


def test_branding_assets_and_no_old_purple_theme():
    css_dir = PROJECT_ROOT / "app" / "static" / "css"
    purple_markers = ["#6142e5", "#6e4eff", "#5637dc", "#4f32cc", "#5b3ce0", "#6d28d9", "#7c3aed", "#ede9fe", "#efebfe", "#f3f0ff"]
    for css_file in css_dir.glob("*.css"):
        content = css_file.read_text(encoding="utf-8").lower()
        for marker in purple_markers:
            assert marker not in content, f"Found old purple color {marker} in {css_file.name}"

    assert (PROJECT_ROOT / "app" / "static" / "assets" / "nobeth-logo-dark.png").exists()
    for tpl in ("base.html", "login.html", "enquiry.html"):
        html = (PROJECT_ROOT / "app" / "templates" / tpl).read_text(encoding="utf-8")
        assert "/static/assets/nobeth-logo-dark.png" in html
        assert "Nobeth Analytics" in html


def test_seed_primary_if_empty_preserves_existing_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "primary.db"
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.setenv("SESSION_SECRET_KEY", "test-primary-secret-key-at-least-32-chars")
    get_settings.cache_clear()
    reset_engine()

    try:
        from app.main import run_database_migrations
        from app.services.auth_service import create_admin_user

        run_database_migrations()
        db = SessionLocal()
        try:
            create_admin_user(db, email="staff@nobethanalytics.com", full_name="Primary Staff", password="StaffPassword1")
        finally:
            db.close()

        res1 = seed_primary_if_empty()
        assert res1["seeded"] is True
        assert res1["leads"] == 20
        assert res1["follow_ups"] == 20
        assert res1["admissions"] == 5

        # Running again must skip because records already exist
        res2 = seed_primary_if_empty()
        assert res2["seeded"] is False
        assert res2["leads"] == 20
    finally:
        reset_engine()
        get_settings.cache_clear()


def test_demo_mode_auto_seeds_on_app_startup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    demo_db = tmp_path / "demo" / "nobeth_crm_demo.db"
    monkeypatch.setenv("APP_ENV", "staging")
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("DATA_DIR", str(demo_db.parent))
    monkeypatch.setenv("DATABASE_PATH", str(demo_db))
    monkeypatch.setenv("BACKUP_DIR", str(demo_db.parent / "backups"))
    monkeypatch.setenv("SESSION_SECRET_KEY", "staging-demo-secret-key-at-least-32-chars")
    get_settings.cache_clear()
    reset_engine()

    try:
        app = create_app()
        with TestClient(app) as c:
            assert c.get("/api/health").status_code == 200
            login = c.post(
                "/api/auth/login",
                json={"email": DEMO_ADMIN_EMAIL, "password": DEMO_ADMIN_PASSWORD},
            )
            assert login.status_code == 200
            c.headers.update({"X-CSRF-Token": login.json()["csrf_token"]})
            assert c.get("/api/dashboard/summary").json()["total_leads"] == 20
            assert c.get("/api/admissions").json()["pagination"]["total"] == 5
    finally:
        reset_engine()
        get_settings.cache_clear()

