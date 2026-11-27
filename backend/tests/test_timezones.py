from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from app.core.errors import AppError
from app.core.timezones import local_day_bounds, resolve_tz


def test_resolve_defaults_to_utc():
    assert resolve_tz(None).key == "UTC"
    assert resolve_tz("").key == "UTC"
    assert resolve_tz("Europe/London").key == "Europe/London"


@pytest.mark.parametrize("name", ["Mars/Base", "../etc/passwd", "not a zone"])
def test_resolve_rejects_unknown(name):
    with pytest.raises(AppError) as err:
        resolve_tz(name)
    assert err.value.status_code == 422
    assert err.value.fields == {"tz": "Unknown time zone."}


def test_bounds_in_la():
    now = datetime(2026, 11, 27, 20, 0, tzinfo=UTC)  # 12:00 in LA
    start, end = local_day_bounds(now, ZoneInfo("America/Los_Angeles"))
    assert start == datetime(2026, 11, 27, 8, 0, tzinfo=UTC)
    assert end == datetime(2026, 11, 28, 8, 0, tzinfo=UTC)


def test_bounds_on_dst_change_day():
    # London clocks go back on 25 Oct 2026, so that local day is 25 hours long
    now = datetime(2026, 10, 25, 12, 0, tzinfo=UTC)
    start, end = local_day_bounds(now, ZoneInfo("Europe/London"))
    assert start == datetime(2026, 10, 24, 23, 0, tzinfo=UTC)
    assert end == datetime(2026, 10, 26, 0, 0, tzinfo=UTC)
