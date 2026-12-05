from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.errors import AppError


def resolve_tz(name: str | None) -> ZoneInfo:
    if not name:
        return ZoneInfo("UTC")
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        raise AppError(
            422,
            "validation_error",
            "Unknown time zone.",
            fields={"tz": "Unknown time zone."},
        ) from None


def local_day_bounds(now: datetime, tz: ZoneInfo) -> tuple[datetime, datetime]:
    # utc [start, end) of the local day containing now
    local = now.astimezone(tz)
    start = datetime(local.year, local.month, local.day, tzinfo=tz)
    end_date = (start.replace(tzinfo=None) + timedelta(days=1)).date()
    end = datetime(end_date.year, end_date.month, end_date.day, tzinfo=tz)
    return start.astimezone(UTC), end.astimezone(UTC)
