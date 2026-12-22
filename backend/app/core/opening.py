"""Opening-hours rules. `now` is always passed in, which keeps these functions testable."""

from datetime import datetime, time
from zoneinfo import ZoneInfo

INDIA = ZoneInfo("Asia/Kolkata")


def within_hours(open_time: time, close_time: time, now: datetime) -> bool:
    """`now` must be timezone-aware. The closing minute itself counts as closed."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    local = now.astimezone(INDIA).time()
    if open_time < close_time:
        return open_time <= local < close_time
    return local >= open_time or local < close_time  # crosses midnight, e.g. 18:00-02:00


def is_open_now(is_open: bool, open_time: time, close_time: time, now: datetime) -> bool:
    """What we tell the user: open for business and inside opening hours."""
    return is_open and within_hours(open_time, close_time, now)


def can_accept_orders(
    is_open: bool, open_time: time, close_time: time, now: datetime, enforce_open_hours: bool
) -> bool:
    """is_open=False always blocks. Opening hours block only when ENFORCE_OPEN_HOURS is on."""
    if not is_open:
        return False
    return not enforce_open_hours or within_hours(open_time, close_time, now)
