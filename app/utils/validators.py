"""Input validation and normalization helpers for names, phones, emails, and enums."""

import re
from typing import Optional, Tuple

from email_validator import EmailNotValidError, validate_email

VALID_SOURCES = (
    "Website",
    "Instagram",
    "LinkedIn",
    "WhatsApp",
    "Phone Call",
    "Referral",
    "Walk-in",
    "Other",
)

VALID_STATUSES = ("New", "Contacted", "Interested", "Enrolled", "Lost")

VALID_CALL_OUTCOMES = (
    "Answered",
    "No Answer",
    "Busy",
    "Call Back Requested",
    "Wrong Number",
    "Not Interested",
    "Other",
)

_ALLOWED_PHONE_CHARS = re.compile(r"^[+\d\s().-]+$")
_COLLAPSE_SPACES = re.compile(r"\s+")


def normalize_name(raw_name: str) -> str:
    """Trim whitespace and collapse internal consecutive spaces while preserving Unicode."""
    cleaned = _COLLAPSE_SPACES.sub(" ", (raw_name or "").strip())
    if len(cleaned) < 2:
        raise ValueError("Full name must be at least 2 characters.")
    if len(cleaned) > 120:
        raise ValueError("Full name must be 120 characters or fewer.")
    return cleaned


def validate_and_normalize_phone(raw_phone: str) -> Tuple[str, str]:
    """
    Validate and normalize phone numbers for Indian and international formats.
    Returns (display_phone, normalized_e164_phone).
    """
    trimmed = _COLLAPSE_SPACES.sub(" ", (raw_phone or "").strip())
    if not trimmed:
        raise ValueError("Phone number is required.")
    if not _ALLOWED_PHONE_CHARS.match(trimmed):
        raise ValueError("Phone number contains invalid characters.")
    if trimmed.count("+") > 1 or ("+" in trimmed and not trimmed.startswith("+")):
        raise ValueError("Invalid placement of '+' in phone number.")

    digits = re.sub(r"\D", "", trimmed)
    if not digits:
        raise ValueError("Phone number must contain digits.")
    if set(digits) == {"0"}:
        raise ValueError("Phone number cannot be all zeros.")

    has_plus = trimmed.startswith("+")

    if has_plus:
        # International E.164 format
        if digits.startswith("91"):
            local_part = digits[2:]
            if len(local_part) != 10 or local_part[0] not in "6789":
                raise ValueError("Indian phone numbers (+91) must have 10 digits starting with 6-9.")
            return trimmed, f"+91{local_part}"
        if len(digits) < 7 or len(digits) > 15:
            raise ValueError("International phone number must have between 7 and 15 digits.")
        if digits.startswith("0"):
            raise ValueError("Country code after '+' cannot start with 0.")
        return trimmed, f"+{digits}"

    # No leading '+'
    # Handle 00 international prefix (e.g., 0044...)
    if digits.startswith("00") and len(digits) >= 9:
        intl = digits[2:]
        if len(intl) > 15 or intl.startswith("0"):
            raise ValueError("Invalid international phone number.")
        return trimmed, f"+{intl}"

    # Handle Indian domestic formats: 10 digits (9876543210), 0 + 10 digits, 91 + 10 digits
    if len(digits) == 10:
        if digits[0] in "6789":
            return trimmed, f"+91{digits}"
        raise ValueError("10-digit Indian mobile numbers must start with 6, 7, 8, or 9 (or include +country code).")
    if len(digits) == 11 and digits.startswith("0") and digits[1] in "6789":
        return trimmed, f"+91{digits[1:]}"
    if len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
        return trimmed, f"+{digits}"

    raise ValueError("Enter a valid 10-digit Indian mobile number or international number starting with '+'.")


def normalize_phone_search_query(raw_query: str) -> str:
    """Strip formatting characters for flexible phone substring matching."""
    return re.sub(r"[\s().-]", "", (raw_query or "").strip())


def validate_and_normalize_email(raw_email: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """
    Validate optional email address.
    Returns (cleaned_email, normalized_lowercase_email) or (None, None) when blank.
    """
    if raw_email is None:
        return None, None
    cleaned = raw_email.strip()
    if not cleaned:
        return None, None
    if len(cleaned) > 255:
        raise ValueError("Email address must be 255 characters or fewer.")
    try:
        info = validate_email(cleaned, check_deliverability=False)
    except EmailNotValidError as exc:
        raise ValueError("Enter a valid email address.") from exc
    normalized = info.normalized.lower()
    return cleaned, normalized


def validate_optional_text(value: Optional[str], max_len: int, field_label: str) -> Optional[str]:
    """Trim optional text field and normalize empty strings to None."""
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > max_len:
        raise ValueError(f"{field_label} must be {max_len} characters or fewer.")
    return cleaned


def slugify(text: str) -> str:
    """Generate URL-safe lowercase slug."""
    cleaned = re.sub(r"[^a-z0-9]+", "-", (text or "").strip().lower()).strip("-")
    return cleaned

