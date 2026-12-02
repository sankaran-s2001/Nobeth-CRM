"""Admission conversion and LMS handoff schemas."""

from datetime import date, datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.utils.validators import validate_and_normalize_email, validate_optional_text


class AdmissionConvertRequest(BaseModel):
    """Convert an eligible lead into a confirmed admission record."""

    course_id: Optional[int] = Field(default=None, ge=1)
    admission_date: Optional[date] = None
    email: Optional[str] = Field(default=None, max_length=255)
    notes: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("email")
    @classmethod
    def clean_email(cls, v: Optional[str]) -> Optional[str]:
        cleaned, _ = validate_and_normalize_email(v)
        return cleaned

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 2000, "Admission notes")


class AdmissionUpdateRequest(BaseModel):
    """Controlled update of admission notes or admission date."""

    admission_date: Optional[date] = None
    notes: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 2000, "Admission notes")


class LmsManualConfirmRequest(BaseModel):
    """Manual confirmation that staff created the student account in Nobeth LMS."""

    lms_student_id: str = Field(..., min_length=2, max_length=120)
    lms_enrollment_id: Optional[str] = Field(default=None, max_length=120)
    notes: Optional[str] = Field(default=None, max_length=500)

    @field_validator("lms_student_id")
    @classmethod
    def clean_ref(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if len(cleaned) < 2:
            raise ValueError("Enter the LMS student reference or ID.")
        return cleaned

    @field_validator("lms_enrollment_id")
    @classmethod
    def clean_enr(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 120, "LMS enrollment reference")

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 500, "Handoff notes")


class LmsHandoffLogResponse(BaseModel):
    """LMS handoff attempt log entry."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    action: str
    status_after: str
    lms_student_ref: Optional[str] = None
    error_message: Optional[str] = None
    created_at_display: str


class AdmissionResponse(BaseModel):
    """Admission record response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    admission_code: str
    lead_id: int
    lead_is_archived: bool = False
    course_id: int
    course_slug: str = ""
    student_name: str
    phone: str
    email: Optional[str] = None
    course_title: str
    admission_date: date
    admission_date_display: str
    admission_status: str
    notes: Optional[str] = None
    lms_handoff_status: str
    lms_student_id: Optional[str] = None
    lms_enrollment_id: Optional[str] = None
    lms_handoff_method: Optional[str] = None
    lms_last_error: Optional[str] = None
    lms_synced_at_display: Optional[str] = None
    lms_api_enabled: bool = False
    created_at: datetime
    created_at_display: str
    handoff_logs: List[LmsHandoffLogResponse] = Field(default_factory=list)

