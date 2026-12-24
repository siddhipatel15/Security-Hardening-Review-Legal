"""UTC datetime helper utilities."""

from datetime import UTC, datetime, timedelta


def utc_now() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


def ensure_utc(value: datetime) -> datetime:
    """Ensure a datetime value is timezone-aware in UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def add_seconds(value: datetime, seconds: int) -> datetime:
    """Return a UTC datetime shifted forward by the given number of seconds."""
    return ensure_utc(value) + timedelta(seconds=seconds)
