"""Common API envelope and error schemas."""

from typing import Any, Dict, Generic, List, Optional, TypeVar
from pydantic import BaseModel, Field

T = TypeVar("T")


class FieldError(BaseModel):
    """Single field validation error detail."""

    field: str
    message: str


class ErrorResponse(BaseModel):
    """Consistent structured error payload returned by exception handlers."""

    success: bool = False
    error_code: str
    message: str
    errors: List[FieldError] = Field(default_factory=list)
    request_id: Optional[str] = None


class PaginationMeta(BaseModel):
    """Pagination metadata for list endpoints."""

    page: int
    page_size: int
    total: int
    total_pages: int


class PaginatedResult(BaseModel, Generic[T]):
    """Generic paginated list response."""

    items: List[T]
    pagination: PaginationMeta


class MessageResponse(BaseModel):
    """Simple confirmation payload."""

    success: bool = True
    message: str
    data: Optional[Dict[str, Any]] = None

