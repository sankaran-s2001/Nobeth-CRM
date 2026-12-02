"""Follow-up task schemas."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.utils.validators import validate_optional_text


class FollowUpCreateRequest(BaseModel):
    """Create a follow-up for a lead."""

    lead_id: int = Field(..., ge=1)
    title: str = Field(..., min_length=2, max_length=200)
    due_date: str = Field(..., min_length=8, max_length=32)
    due_time: str = Field(default="10:30", min_length=4, max_length=10)
    notes: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("title")
    @classmethod
    def clean_title(cls, v: str) -> str:
        cleaned = " ".join((v or "").strip().split())
        if len(cleaned) < 2:
            raise ValueError("Follow-up purpose must be at least 2 characters.")
        return cleaned

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 2000, "Follow-up notes")


class FollowUpUpdateRequest(BaseModel):
    """Reschedule or edit a pending follow-up."""

    title: Optional[str] = Field(default=None, min_length=2, max_length=200)
    due_date: Optional[str] = Field(default=None, min_length=8, max_length=32)
    due_time: Optional[str] = Field(default=None, min_length=4, max_length=10)
    notes: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("title")
    @classmethod
    def clean_title(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = " ".join(v.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Follow-up purpose must be at least 2 characters.")
        return cleaned

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 2000, "Follow-up notes")


class FollowUpCancelRequest(BaseModel):
    """Cancellation requires an explicit reason."""

    reason: str = Field(..., min_length=2, max_length=500)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if len(cleaned) < 2:
            raise ValueError("Cancellation reason is required.")
        return cleaned


class FollowUpResponse(BaseModel):
    """Serialized follow-up item with computed overdue/due_today state."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: int
    lead_name: str
    lead_phone: str
    lead_status: str
    lead_is_archived: bool
    course_title: str
    title: str
    notes: Optional[str] = None
    due_at: datetime
    due_date_local: str
    due_time_local: str
    due_at_display: str
    status: str
    bucket: str
    is_overdue: bool
    completed_at_display: Optional[str] = None
    cancelled_at_display: Optional[str] = None
    cancellation_reason: Optional[str] = None
    created_at_display: str

