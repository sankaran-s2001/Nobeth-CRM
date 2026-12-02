"""UTC storage and timezone-aware conversion utilities (default Asia/Kolkata)."""

from datetime import date, datetime, time, timedelta, timezone
from typing import Optional, Tuple
from zoneinfo import ZoneInfo

from app.config import get_settings


def get_app_timezone(tz_name: Optional[str] = None) -> ZoneInfo:
    """Return the configured ZoneInfo timezone object."""
    name = tz_name or get_settings().timezone
    return ZoneInfo(name)


def utc_now() -> datetime:
    """Return current UTC aware datetime (microseconds cleared for SQLite consistency)."""
    return datetime.now(timezone.utc).replace(microsecond=0)


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """Ensure a datetime object is timezone-aware in UTC."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def to_local_datetime(dt: Optional[datetime], tz_name: Optional[str] = None) -> Optional[datetime]:
    """Convert a UTC/aware datetime into the configured local timezone."""
    if dt is None:
        return None
    aware = ensure_utc(dt)
    return aware.astimezone(get_app_timezone(tz_name))


def parse_local_datetime_input(
    date_str: str,
    time_str: Optional[str] = None,
    tz_name: Optional[str] = None,
) -> datetime:
    """Parse a local date (YYYY-MM-DD) and optional time (HH:MM) into UTC aware datetime."""
    tz = get_app_timezone(tz_name)
    cleaned_date = (date_str or "").strip()
    cleaned_time = (time_str or "10:00").strip()
    if "T" in cleaned_date and not time_str:
        # Support ISO-like local datetime string (YYYY-MM-DDTHH:MM)
        parsed = datetime.fromisoformat(cleaned_date)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=tz)
        return parsed.astimezone(timezone.utc).replace(microsecond=0)

    d = date.fromisoformat(cleaned_date)
    parts = cleaned_time.split(":")
    if len(parts) < 2:
        raise ValueError("Time must be in HH:MM format.")
    hour = int(parts[0])
    minute = int(parts[1])
    second = int(parts[2]) if len(parts) >= 3 else 0
    local_dt = datetime.combine(d, time(hour=hour, minute=minute, second=second), tzinfo=tz)
    return local_dt.astimezone(timezone.utc).replace(microsecond=0)


def parse_iso_to_utc(value: str, default_tz_name: Optional[str] = None) -> datetime:
    """Parse an ISO-8601 datetime string into UTC aware datetime."""
    raw = (value or "").strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    parsed = datetime.fromisoformat(raw)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=get_app_timezone(default_tz_name))
    return parsed.astimezone(timezone.utc).replace(microsecond=0)


def local_day_bounds_utc(
    target_date: Optional[date] = None,
    tz_name: Optional[str] = None,
    now_utc: Optional[datetime] = None,
) -> Tuple[datetime, datetime]:
    """Return UTC (start_inclusive, end_exclusive) for a local calendar day."""
    tz = get_app_timezone(tz_name)
    if target_date is None:
        ref = ensure_utc(now_utc) or utc_now()
        target_date = ref.astimezone(tz).date()
    start_local = datetime.combine(target_date, time.min, tzinfo=tz)
    end_local = datetime.combine(target_date + timedelta(days=1), time.min, tzinfo=tz)
    return start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc)


def local_date_range_to_utc(
    start_date: date,
    end_date: date,
    tz_name: Optional[str] = None,
) -> Tuple[datetime, datetime]:
    """Convert inclusive local start_date..end_date to UTC [start, end_exclusive)."""
    if start_date > end_date:
        raise ValueError("Start date cannot be after end date.")
    tz = get_app_timezone(tz_name)
    start_local = datetime.combine(start_date, time.min, tzinfo=tz)
    end_local = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=tz)
    return start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc)


def format_local_datetime(dt: Optional[datetime], tz_name: Optional[str] = None) -> Optional[str]:
    """Format a UTC datetime for display in local timezone (e.g. 'Jul 24, 2026, 11:20 AM')."""
    local_dt = to_local_datetime(dt, tz_name)
    if local_dt is None:
        return None
    hour_12 = local_dt.strftime("%I").lstrip("0") or "12"
    return f"{local_dt.strftime('%b')} {local_dt.day}, {local_dt.year}, {hour_12}:{local_dt.strftime('%M %p')}"


def format_local_date(dt: Optional[datetime], tz_name: Optional[str] = None) -> Optional[str]:
    """Format a UTC datetime as local date string (e.g. 'Jul 26, 2026')."""
    local_dt = to_local_datetime(dt, tz_name)
    if local_dt is None:
        return None
    return f"{local_dt.strftime('%b')} {local_dt.day}, {local_dt.year}"


def classify_followup_bucket(
    due_at: datetime,
    status: str,
    tz_name: Optional[str] = None,
    now_utc: Optional[datetime] = None,
) -> str:
    """Classify a follow-up into 'overdue', 'due_today', 'upcoming', 'completed', or 'cancelled'."""
    if status == "Completed":
        return "completed"
    if status == "Cancelled":
        return "cancelled"
    ref_now = ensure_utc(now_utc) or utc_now()
    due_utc = ensure_utc(due_at)
    if due_utc < ref_now:
        return "overdue"
    _, end_of_today_utc = local_day_bounds_utc(tz_name=tz_name, now_utc=ref_now)
    if due_utc < end_of_today_utc:
        return "due_today"
    return "upcoming"


def greeting_for_hour(tz_name: Optional[str] = None, now_utc: Optional[datetime] = None) -> str:
    """Return dynamic local-time greeting."""
    ref = ensure_utc(now_utc) or utc_now()
    local_hour = ref.astimezone(get_app_timezone(tz_name)).hour
    if local_hour < 12:
        return "Good Morning!"
    if local_hour < 17:
        return "Good Afternoon!"
    return "Good Evening!"

