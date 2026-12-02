"""Database integrity, foreign keys, migrations, backup, and restore tests."""

from datetime import date
import sqlite3
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.database.database import SessionLocal, reset_engine
from app.database.models import Admission, Course, Lead
from app.services.backup_service import (
    create_sqlite_backup,
    restore_sqlite_backup,
    verify_backup_integrity,
)


def test_sqlite_foreign_keys_and_unique_admission_constraint(isolated_env):
    db = SessionLocal()
    try:
        fk = db.execute(text("PRAGMA foreign_keys;")).scalar_one()
        assert fk == 1

        course = db.query(Course).first()
        assert course is not None

        lead = Lead(
            full_name="DB Constraint Test",
            phone="9876543210",
            phone_normalized="+919876543210",
            course_id=course.id,
            course_name_snapshot=course.title,
            source="Website",
            status="Enrolled",
        )
        db.add(lead)
        db.flush()

        adm1 = Admission(
            admission_code="ADM-2026-9001",
            lead_id=lead.id,
            course_id=course.id,
            student_name=lead.full_name,
            phone=lead.phone,
            phone_normalized=lead.phone_normalized,
            course_name_snapshot=course.title,
            admission_date=date(2026, 11, 28),
        )
        db.add(adm1)
        db.commit()

        adm2 = Admission(
            admission_code="ADM-2026-9002",
            lead_id=lead.id,
            course_id=course.id,
            student_name=lead.full_name,
            phone=lead.phone,
            phone_normalized=lead.phone_normalized,
            course_name_snapshot=course.title,
            admission_date=date(2026, 11, 28),
        )
        db.add(adm2)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    finally:
        db.close()


def test_backup_verification_and_isolated_restore(isolated_env, auth_client, tmp_path):
    courses = auth_client.get("/api/courses").json()
    lead_resp = auth_client.post(
        "/api/leads",
        json={
            "full_name": "Backup Persistence Student",
            "phone": "9876500111",
            "course_id": courses[0]["id"],
            "source": "Phone Call",
        },
    )
    assert lead_resp.status_code == 201
    lead_id = lead_resp.json()["id"]

    backup_path = create_sqlite_backup()
    assert backup_path.exists()
    info = verify_backup_integrity(backup_path)
    assert info["ok"] is True

    # Mutate live DB after backup
    auth_client.post(f"/api/leads/{lead_id}/archive", json={"reason": "Post-backup test"})
    assert auth_client.get(f"/api/leads/{lead_id}").json()["is_archived"] is True

    # Restore backup into an isolated target DB and verify pre-archive state
    restored_target = tmp_path / "isolated_restore.db"
    restore_sqlite_backup(backup_path, target_db_path=restored_target, create_safety_backup=False)
    conn = sqlite3.connect(str(restored_target))
    try:
        row = conn.execute("SELECT full_name, is_archived FROM leads WHERE id = ?", (lead_id,)).fetchone()
        assert row == ("Backup Persistence Student", 0)
    finally:
        conn.close()

    # Verify engine reopen persistence on live DB
    reset_engine()
    recheck = auth_client.get(f"/api/leads/{lead_id}")
    assert recheck.status_code == 200
    assert recheck.json()["full_name"] == "Backup Persistence Student"

