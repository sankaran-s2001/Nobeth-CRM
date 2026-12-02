"""Course catalog schemas."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.utils.validators import validate_optional_text


class CourseCreateRequest(BaseModel):
    """Create a new course in Settings."""

    title: str = Field(..., min_length=2, max_length=150)
    duration_text: Optional[str] = Field(default=None, max_length=60)
    level: Optional[str] = Field(default="beginner", max_length=40)
    description: Optional[str] = Field(default=None, max_length=2000)
    is_active: bool = True
    display_order: int = Field(default=10, ge=1, le=999)

    @field_validator("title")
    @classmethod
    def clean_title(cls, v: str) -> str:
        cleaned = " ".join((v or "").strip().split())
        if len(cleaned) < 2:
            raise ValueError("Course title must be at least 2 characters.")
        return cleaned

    @field_validator("duration_text")
    @classmethod
    def clean_duration(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 60, "Duration")

    @field_validator("level")
    @classmethod
    def clean_level(cls, v: Optional[str]) -> Optional[str]:
        cleaned = validate_optional_text(v, 40, "Level")
        if cleaned and cleaned.lower() not in ("beginner", "intermediate", "advanced"):
            raise ValueError("Level must be beginner, intermediate, or advanced.")
        return cleaned.lower() if cleaned else None

    @field_validator("description")
    @classmethod
    def clean_description(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 2000, "Description")


class CourseUpdateRequest(BaseModel):
    """Update an existing course."""

    title: Optional[str] = Field(default=None, min_length=2, max_length=150)
    duration_text: Optional[str] = Field(default=None, max_length=60)
    level: Optional[str] = Field(default=None, max_length=40)
    description: Optional[str] = Field(default=None, max_length=2000)
    is_active: Optional[bool] = None
    display_order: Optional[int] = Field(default=None, ge=1, le=999)

    @field_validator("title")
    @classmethod
    def clean_title(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = " ".join(v.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Course title must be at least 2 characters.")
        return cleaned

    @field_validator("duration_text")
    @classmethod
    def clean_duration(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 60, "Duration")

    @field_validator("level")
    @classmethod
    def clean_level(cls, v: Optional[str]) -> Optional[str]:
        cleaned = validate_optional_text(v, 40, "Level")
        if cleaned and cleaned.lower() not in ("beginner", "intermediate", "advanced"):
            raise ValueError("Level must be beginner, intermediate, or advanced.")
        return cleaned.lower() if cleaned else None

    @field_validator("description")
    @classmethod
    def clean_description(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_text(v, 2000, "Description")


class CourseResponse(BaseModel):
    """Serialized course catalog item."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    slug: str
    duration_text: Optional[str] = None
    level: Optional[str] = None
    description: Optional[str] = None
    is_active: bool
    display_order: int
    lead_count: int = 0
    admission_count: int = 0
    created_at: datetime
    updated_at: datetime

