"""Public website enquiry form schemas."""

from typing import Optional
from pydantic import BaseModel, Field, field_validator

from app.utils.validators import (
    normalize_name,
    validate_and_normalize_email,
    validate_and_normalize_phone,
    validate_optional_text,
)

DEFAULT_CONSENT_STATEMENT = (
    "I agree to be contacted by Nobeth Analytics regarding this course enquiry."
)


class PublicEnquiryCreateRequest(BaseModel):
    """Public website enquiry submission payload."""

    full_name: str = Field(..., min_length=2, max_length=120)
    phone: str = Field(..., min_length=7, max_length=32)
    email: Optional[str] = Field(default=None, max_length=255)
    course_id: int = Field(..., ge=1)
    message: Optional[str] = Field(default=None, max_length=1500)
    preferred_contact_time: Optional[str] = Field(default=None, max_length=100)
    consent_given: bool = Field(...)
    consent_text: Optional[str] = Field(default=None, max_length=500)
    idempotency_key: Optional[str] = Field(default=None, max_length=120)
    # Honeypot spam trap field (must remain empty)
    website_url: Optional[str] = Field(default=None, max_length=255)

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

    @field_validator("message")
    @classmethod
    def clean_message(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 1500, "Message")

    @field_validator("preferred_contact_time")
    @classmethod
    def clean_preferred_time(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 100, "Preferred contact time")


class PublicEnquiryResponse(BaseModel):
    """Privacy-safe response returned to public website visitors (no internal IDs or lead PII)."""

    success: bool = True
    message: str = "Thank you for your enquiry. Our team will contact you."

