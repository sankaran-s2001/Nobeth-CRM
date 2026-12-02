"""SQLAlchemy 2.x ORM models for Nobeth Analytics CRM."""

from datetime import date, datetime, timezone
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.database import Base
from app.utils.datetime_utils import utc_now


class UTCDateTime(TypeDecorator):
    """Store UTC datetimes in SQLite and always return timezone-aware UTC datetime objects."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: Optional[datetime], dialect) -> Optional[datetime]:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def process_result_value(self, value: Optional[datetime], dialect) -> Optional[datetime]:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class User(Base):
    """Staff administrator accounts (no student login in CRM)."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(30), nullable=False, default="admin")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    password_changed_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now
    )


class Course(Base):
    """Course catalog aligned with official Nobeth LMS courses."""

    __tablename__ = "courses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(150), nullable=False, unique=True)
    slug: Mapped[str] = mapped_column(String(160), nullable=False, unique=True, index=True)
    duration_text: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    level: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now
    )


class Lead(Base):
    """Prospective student enquiry and admissions pipeline record."""

    __tablename__ = "leads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    phone_normalized: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    email_normalized: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)

    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    course_name_snapshot: Mapped[str] = mapped_column(String(150), nullable=False)

    source: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    source_details: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="New", index=True)
    lost_reason: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    preferred_contact_time: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    consent_given: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    consent_text: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    consent_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)

    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    archived_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    archived_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    potential_duplicate_of_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("leads.id", ondelete="SET NULL"), nullable=True
    )
    duplicate_resolution_status: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)

    created_by_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now
    )

    course: Mapped[Course] = relationship("Course")
    activities: Mapped[List["Activity"]] = relationship(
        "Activity", back_populates="lead", order_by="Activity.created_at.desc()"
    )
    follow_ups: Mapped[List["FollowUp"]] = relationship(
        "FollowUp", back_populates="lead", order_by="FollowUp.due_at.asc()"
    )
    admission: Mapped[Optional["Admission"]] = relationship(
        "Admission", back_populates="lead", uselist=False
    )

    __table_args__ = (
        Index("ix_leads_active_created", "is_archived", "created_at"),
        Index("ix_leads_active_status", "is_archived", "status"),
    )


class Activity(Base):
    """Chronological timeline for notes, manual calls, status updates, follow-ups, and handoffs."""

    __tablename__ = "activities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lead_id: Mapped[int] = mapped_column(
        ForeignKey("leads.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    activity_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    summary: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[Optional[str]] = mapped_column(
        String(120), nullable=True, unique=True, index=True
    )
    edited_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now, index=True)

    lead: Mapped[Lead] = relationship("Lead", back_populates="activities")
    user: Mapped[Optional[User]] = relationship("User")

    __table_args__ = (Index("ix_activities_lead_created", "lead_id", "created_at"),)


class FollowUp(Base):
    """Scheduled follow-up tasks linked to leads."""

    __tablename__ = "follow_ups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lead_id: Mapped[int] = mapped_column(
        ForeignKey("leads.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    created_by_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    due_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Pending", index=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    cancellation_reason: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now
    )

    lead: Mapped[Lead] = relationship("Lead", back_populates="follow_ups")
    created_by: Mapped[Optional[User]] = relationship("User")

    __table_args__ = (Index("ix_followups_status_due", "status", "due_at"),)


class Admission(Base):
    """Confirmed student enrollment record created only via transactional lead conversion."""

    __tablename__ = "admissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    admission_code: Mapped[str] = mapped_column(String(40), nullable=False, unique=True, index=True)
    lead_id: Mapped[int] = mapped_column(
        ForeignKey("leads.id", ondelete="RESTRICT"), nullable=False, unique=True, index=True
    )
    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    student_name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    phone_normalized: Mapped[str] = mapped_column(String(32), nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    course_name_snapshot: Mapped[str] = mapped_column(String(150), nullable=False)
    admission_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    admission_status: Mapped[str] = mapped_column(String(30), nullable=False, default="Confirmed")
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    lms_handoff_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="Ready for Handoff", index=True
    )
    lms_student_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    lms_enrollment_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    lms_handoff_method: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    lms_last_error: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    lms_synced_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)

    created_by_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now
    )

    lead: Mapped[Lead] = relationship("Lead", back_populates="admission")
    course: Mapped[Course] = relationship("Course")
    handoff_logs: Mapped[List["LmsHandoffLog"]] = relationship(
        "LmsHandoffLog", back_populates="admission", order_by="LmsHandoffLog.created_at.desc()"
    )


class LmsHandoffLog(Base):
    """Audit trail for LMS exports, API sync attempts, and manual confirmations."""

    __tablename__ = "lms_handoff_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    admission_id: Mapped[int] = mapped_column(
        ForeignKey("admissions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    status_after: Mapped[str] = mapped_column(String(40), nullable=False)
    lms_student_ref: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    details_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now, index=True)

    admission: Mapped[Admission] = relationship("Admission", back_populates="handoff_logs")


class EnquirySubmission(Base):
    """Public website enquiry records for idempotency, consent auditing, and duplicate review."""

    __tablename__ = "enquiry_submissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    idempotency_key: Mapped[Optional[str]] = mapped_column(
        String(120), nullable=True, unique=True, index=True
    )
    lead_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("leads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    matched_existing_lead_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("leads.id", ondelete="SET NULL"), nullable=True
    )
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    phone_normalized: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    email_normalized: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="RESTRICT"), nullable=False
    )
    message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    consent_given: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    consent_text: Mapped[str] = mapped_column(String(500), nullable=False)
    consent_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="created_lead")
    source_ip_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now, index=True)


class LoginAttempt(Base):
    """Security audit log for login rate-limiting and lockout protection."""

    __tablename__ = "login_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email_normalized: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    ip_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    attempted_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now, index=True)


class AppSetting(Base):
    """Minimal application key-value settings persisted in SQLite."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now
    )

