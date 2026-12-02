"""Lead management request and response schemas."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.utils.validators import (
    VALID_SOURCES,
    VALID_STATUSES,
    normalize_name,
    validate_and_normalize_email,
    validate_and_normalize_phone,
    validate_optional_text,
)


class LeadCreateRequest(BaseModel):
    """Manual lead creation payload from CRM UI or API."""

    full_name: str = Field(..., min_length=2, max_length=120)
    phone: str = Field(..., min_length=7, max_length=32)
    email: Optional[str] = Field(default=None, max_length=255)
    course_id: int = Field(..., ge=1)
    source: str = Field(..., max_length=40)
    source_details: Optional[str] = Field(default=None, max_length=255)
    status: str = Field(default="New", max_length=30)
    message: Optional[str] = Field(default=None, max_length=2000)
    preferred_contact_time: Optional[str] = Field(default=None, max_length=100)
    consent_given: bool = False
    initial_note: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        return normalize_name(v)

    @field_validator("phone")
    @classmethod
    def clean_phone(cls, v: str) -> str:
        display, _ = validate_and_normalize_phone(v)
        return display

    @field_validator("email")
    @classmethod
    def clean_email(cls, v: Optional[str]) -> Optional[str]:
        cleaned, _ = validate_and_normalize_email(v)
        return cleaned

    @field_validator("source")
    @classmethod
    def check_source(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if cleaned not in VALID_SOURCES:
            raise ValueError(f"Source must be one of: {', '.join(VALID_SOURCES)}.")
        return cleaned

    @field_validator("status")
    @classmethod
    def check_initial_status(cls, v: str) -> str:
        cleaned = (v or "New").strip()
        if cleaned not in ("New", "Contacted", "Interested"):
            raise ValueError("Initial status for a new lead must be New, Contacted, or Interested.")
        return cleaned

    @field_validator("source_details")
    @classmethod
    def clean_source_details(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 255, "Source details")

    @field_validator("message")
    @classmethod
    def clean_message(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 2000, "Additional message")

    @field_validator("preferred_contact_time")
    @classmethod
    def clean_preferred_time(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 100, "Preferred contact time")

    @field_validator("initial_note")
    @classmethod
    def clean_initial_note(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 2000, "Initial note")


class LeadUpdateRequest(BaseModel):
    """Partial update of editable lead fields (protected fields excluded)."""

    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    phone: Optional[str] = Field(default=None, min_length=7, max_length=32)
    email: Optional[str] = Field(default=None, max_length=255)
    course_id: Optional[int] = Field(default=None, ge=1)
    source: Optional[str] = Field(default=None, max_length=40)
    source_details: Optional[str] = Field(default=None, max_length=255)
    message: Optional[str] = Field(default=None, max_length=2000)
    preferred_contact_time: Optional[str] = Field(default=None, max_length=100)
    status: Optional[str] = Field(default=None, max_length=30)
    lost_reason: Optional[str] = Field(default=None, max_length=500)

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return normalize_name(v)

    @field_validator("phone")
    @classmethod
    def clean_phone(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        display, _ = validate_and_normalize_phone(v)
        return display

    @field_validator("email")
    @classmethod
    def clean_email(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned, _ = validate_and_normalize_email(v)
        return cleaned

    @field_validator("source")
    @classmethod
    def check_source(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if cleaned not in VALID_SOURCES:
            raise ValueError(f"Source must be one of: {', '.join(VALID_SOURCES)}.")
        return cleaned

    @field_validator("status")
    @classmethod
    def check_status(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if cleaned not in VALID_STATUSES:
            raise ValueError(f"Status must be one of: {', '.join(VALID_STATUSES)}.")
        return cleaned

    @field_validator("source_details")
    @classmethod
    def clean_source_details(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 255, "Source details")

    @field_validator("message")
    @classmethod
    def clean_message(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 2000, "Additional message")

    @field_validator("preferred_contact_time")
    @classmethod
    def clean_preferred_time(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 100, "Preferred contact time")

    @field_validator("lost_reason")
    @classmethod
    def clean_lost_reason(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 500, "Lost reason")


class LeadStatusChangeRequest(BaseModel):
    """Explicit lead status transition payload (cannot transition directly to Enrolled)."""

    status: str = Field(..., max_length=30)
    reason: Optional[str] = Field(default=None, max_length=500)

    @field_validator("status")
    @classmethod
    def check_status(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if cleaned not in VALID_STATUSES:
            raise ValueError(f"Status must be one of: {', '.join(VALID_STATUSES)}.")
        return cleaned

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 500, "Reason")


class LeadArchiveRequest(BaseModel):
    """Archive request with optional reason."""

    reason: Optional[str] = Field(default=None, max_length=255)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 255, "Archive reason")


class LeadDuplicateResolveRequest(BaseModel):
    """Staff decision on a potential duplicate lead."""

    decision: str = Field(..., pattern="^(keep_separate|associate_existing)$")
    notes: Optional[str] = Field(default=None, max_length=500)

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 500, "Resolution notes")


class LeadListItemResponse(BaseModel):
    """Lead table row representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    phone: str
    phone_normalized: str
    email: Optional[str] = None
    course_id: int
    course_title: str
    source: str
    status: str
    is_archived: bool
    next_followup_at: Optional[datetime] = None
    next_followup_display: Optional[str] = None
    next_followup_overdue: bool = False
    potential_duplicate_of_id: Optional[int] = None
    duplicate_resolution_status: Optional[str] = None
    created_at: datetime
    created_at_display: str
    updated_at: datetime


class DuplicateMatchSummary(BaseModel):
    """Summary of an existing matching lead when potential duplicate exists."""

    id: int
    full_name: str
    phone: str
    email: Optional[str] = None
    course_title: str
    status: str
    is_archived: bool
    created_at_display: str


class LeadDetailResponse(LeadListItemResponse):
    """Full lead record for profile panel and full detail page."""

    source_details: Optional[str] = None
    lost_reason: Optional[str] = None
    message: Optional[str] = None
    preferred_contact_time: Optional[str] = None
    consent_given: bool
    consent_text: Optional[str] = None
    consent_at_display: Optional[str] = None
    archived_at_display: Optional[str] = None
    archived_reason: Optional[str] = None
    updated_at_display: str
    duplicate_match: Optional[DuplicateMatchSummary] = None
    admission_id: Optional[int] = None
    admission_code: Optional[str] = None
    lms_handoff_status: Optional[str] = None

