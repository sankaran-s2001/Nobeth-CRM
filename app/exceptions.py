"""Domain exceptions mapped cleanly to structured HTTP JSON responses."""

from typing import Dict, List, Optional
from app.schemas.common import FieldError


class CRMException(Exception):
    """Base application exception with structured error code and HTTP status."""

    def __init__(
        self,
        error_code: str,
        message: str,
        status_code: int = 400,
        errors: Optional[List[FieldError]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message
        self.status_code = status_code
        self.errors = errors or []
        self.headers = headers or {}


class ValidationError(CRMException):
    def __init__(
        self,
        message: str,
        errors: Optional[List[FieldError]] = None,
        error_code: str = "VALIDATION_ERROR",
    ) -> None:
        super().__init__(error_code=error_code, message=message, status_code=422, errors=errors)


class NotFoundError(CRMException):
    def __init__(self, message: str = "Record not found.", error_code: str = "NOT_FOUND") -> None:
        super().__init__(error_code=error_code, message=message, status_code=404)


class ConflictError(CRMException):
    def __init__(self, message: str, error_code: str = "CONFLICT") -> None:
        super().__init__(error_code=error_code, message=message, status_code=409)


class AuthenticationError(CRMException):
    def __init__(self, message: str = "Authentication required.", error_code: str = "UNAUTHORIZED") -> None:
        super().__init__(error_code=error_code, message=message, status_code=401)


class AuthorizationError(CRMException):
    def __init__(self, message: str = "Access denied.", error_code: str = "FORBIDDEN") -> None:
        super().__init__(error_code=error_code, message=message, status_code=403)


class RateLimitError(CRMException):
    def __init__(self, message: str, retry_after: int = 60, error_code: str = "RATE_LIMIT_EXCEEDED") -> None:
        super().__init__(
            error_code=error_code,
            message=message,
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )


class ExternalServiceError(CRMException):
    def __init__(self, message: str, error_code: str = "LMS_SYNC_FAILED", status_code: int = 502) -> None:
        super().__init__(error_code=error_code, message=message, status_code=status_code)


class DatabaseUnavailableError(CRMException):
    def __init__(self, message: str = "Database operation failed. Please try again.") -> None:
        super().__init__(error_code="DATABASE_ERROR", message=message, status_code=503)

