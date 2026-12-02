"""Unit tests for validators, normalization, timezone boundaries, and follow-up buckets."""

from datetime import date, datetime, timezone
import pytest

from app.utils.datetime_utils import (
    classify_followup_bucket,
    local_date_range_to_utc,
    local_day_bounds_utc,
    parse_local_datetime_input,
)
from app.utils.validators import (
    normalize_name,
    validate_and_normalize_email,
    validate_and_normalize_phone,
)


def test_phone_normalization_indian_and_international():
    assert validate_and_normalize_phone(" 9876543210 ") == ("9876543210", "+919876543210")
    assert validate_and_normalize_phone("+91 98765-43210") == ("+91 98765-43210", "+919876543210")
    assert validate_and_normalize_phone("09876543210") == ("09876543210", "+919876543210")
    assert validate_and_normalize_phone("919876543210") == ("919876543210", "+919876543210")
    assert validate_and_normalize_phone("+1 (415) 555-0199") == ("+1 (415) 555-0199", "+14155550199")
    assert validate_and_normalize_phone("+44 7700 900077") == ("+44 7700 900077", "+447700900077")


@pytest.mark.parametrize(
    "bad_phone",
    ["", "   ", "12345", "0000000000", "98765abc10", "+0123456789", "5123456789", "91+9876543210"],
)
def test_invalid_phones_rejected(bad_phone):
    with pytest.raises(ValueError):
        validate_and_normalize_phone(bad_phone)


def test_email_normalization():
    assert validate_and_normalize_email(None) == (None, None)
    assert validate_and_normalize_email("   ") == (None, None)
    assert validate_and_normalize_email("  Arun.Kumar@Example.COM ") == (
        "Arun.Kumar@Example.COM",
        "arun.kumar@example.com",
    )
    with pytest.raises(ValueError):
        validate_and_normalize_email("not-an-email")


def test_unicode_name_preserved():
    assert normalize_name("  அருண்   குமார்  ") == "அருண் குமார்"
    assert normalize_name("  José María  ") == "José María"
    with pytest.raises(ValueError):
        normalize_name("   ")
    with pytest.raises(ValueError):
        normalize_name("A")


def test_timezone_ist_midnight_and_followup_buckets():
    # 2026-11-28 23:30 IST == 2026-11-28 18:00 UTC
    now_utc = datetime(2026, 11, 28, 18, 0, tzinfo=timezone.utc)
    start_utc, end_utc = local_day_bounds_utc(tz_name="Asia/Kolkata", now_utc=now_utc)
    # 2026-11-28 00:00 IST == 2026-11-27 18:30 UTC
    assert start_utc == datetime(2026, 11, 27, 18, 30, tzinfo=timezone.utc)
    assert end_utc == datetime(2026, 11, 28, 18, 30, tzinfo=timezone.utc)

    # Due 23:55 IST (18:25 UTC) is still due_today!
    due_tonight = parse_local_datetime_input("2026-11-28", "23:55", tz_name="Asia/Kolkata")
    assert classify_followup_bucket(due_tonight, "Pending", tz_name="Asia/Kolkata", now_utc=now_utc) == "due_today"

    # Due 00:05 IST on Nov 29 (18:35 UTC) is upcoming!
    due_after_midnight = parse_local_datetime_input("2026-11-29", "00:05", tz_name="Asia/Kolkata")
    assert classify_followup_bucket(due_after_midnight, "Pending", tz_name="Asia/Kolkata", now_utc=now_utc) == "upcoming"

    # Overdue by 1 minute
    overdue_one_min = datetime(2026, 11, 28, 17, 59, tzinfo=timezone.utc)
    assert classify_followup_bucket(overdue_one_min, "Pending", tz_name="Asia/Kolkata", now_utc=now_utc) == "overdue"

    # Completed overrides date
    assert classify_followup_bucket(overdue_one_min, "Completed", tz_name="Asia/Kolkata", now_utc=now_utc) == "completed"


def test_local_date_range_rejects_inverted_dates():
    with pytest.raises(ValueError):
        local_date_range_to_utc(date(2026, 11, 30), date(2026, 11, 1), tz_name="Asia/Kolkata")

