"""Notes, manual call logs, and activity timeline schemas."""

from datetime import datetime
from typing import Any, Dict, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.utils.validators import VALID_CALL_OUTCOMES, validate_optional_text


class NoteCreateRequest(BaseModel):
    """Add a staff note to a lead."""

    body: str = Field(..., min_length=1, max_length=3000)
    idempotency_key: Optional[str] = Field(default=None, max_length=120)

    @field_validator("body")
    @classmethod
    def clean_body(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned:
            raise ValueError("Note content cannot be empty.")
        if len(cleaned) > 3000:
            raise ValueError("Note must be 3000 characters or fewer.")
        return cleaned


class NoteUpdateRequest(BaseModel):
    """Correct an existing note while recording modification metadata."""

    body: str = Field(..., min_length=1, max_length=3000)
    edit_reason: Optional[str] = Field(default=None, max_length=255)

    @field_validator("body")
    @classmethod
    def clean_body(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned:
            raise ValueError("Note content cannot be empty.")
        return cleaned

    @field_validator("edit_reason")
    @classmethod
    def clean_reason(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 255, "Edit reason")


class CallCreateRequest(BaseModel):
    """Manual call outcome logging schema (no automated calling)."""

    outcome: str = Field(..., max_length=50)
    called_at: Optional[str] = Field(default=None, max_length=40)
    notes: Optional[str] = Field(default=None, max_length=2000)
    next_followup_date: Optional[str] = Field(default=None, max_length=20)
    next_followup_time: Optional[str] = Field(default="10:30", max_length=10)
    next_followup_title: Optional[str] = Field(default=None, max_length=200)
    idempotency_key: Optional[str] = Field(default=None, max_length=120)

    @field_validator("outcome")
    @classmethod
    def check_outcome(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if cleaned not in VALID_CALL_OUTCOMES:
            raise ValueError(f"Call outcome must be one of: {', '.join(VALID_CALL_OUTCOMES)}.")
        return cleaned

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 2000, "Call notes")

    @field_validator("next_followup_title")
    @classmethod
    def clean_followup_title(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 200, "Follow-up purpose")


class ActivityResponse(BaseModel):
    """Timeline entry response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: int
    user_id: Optional[int] = None
    staff_name: Optional[str] = None
    activity_type: str
    summary: str
    body: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    edited_at: Optional[datetime] = None
    edited_at_display: Optional[str] = None
    created_at: datetime
    created_at_display: str

