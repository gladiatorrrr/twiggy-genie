from datetime import UTC, datetime, time

import pytest

from app.core.opening import INDIA, can_accept_orders, is_open_now, within_hours

DAY = (time(10), time(23))
NIGHT = (time(18), time(2))


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 1, 15, hour, minute, tzinfo=INDIA)


@pytest.mark.parametrize(
    ("hours", "now", "expected"),
    [
        (DAY, at(9, 59), False),
        (DAY, at(10), True),
        (DAY, at(22, 59), True),
        (DAY, at(23), False),
        (NIGHT, at(17, 59), False),
        (NIGHT, at(18), True),
        (NIGHT, at(0), True),
        (NIGHT, at(1, 59), True),
        (NIGHT, at(2), False),
    ],
)
def test_within_hours(hours, now, expected):
    assert within_hours(*hours, now) is expected


def test_server_time_is_converted_to_india():
    # 05:00 UTC is 10:30 in India.
    assert within_hours(*DAY, datetime(2026, 1, 15, 5, tzinfo=UTC))


def test_naive_time_is_rejected():
    with pytest.raises(ValueError):
        within_hours(*DAY, datetime(2026, 1, 15, 12))


def test_closed_restaurant_is_never_shown_as_open():
    assert is_open_now(True, *DAY, at(12)) is True
    assert is_open_now(False, *DAY, at(12)) is False


@pytest.mark.parametrize(
    ("is_open", "now", "enforce", "expected"),
    [
        (True, at(12), False, True),
        (True, at(12), True, True),
        (True, at(4), False, True),  # out of hours, not enforced: allowed
        (True, at(4), True, False),  # out of hours, enforced: blocked
        (False, at(12), False, False),  # is_open=False blocks either way
        (False, at(12), True, False),
    ],
)
def test_can_accept_orders(is_open, now, enforce, expected):
    assert can_accept_orders(is_open, *DAY, now, enforce_open_hours=enforce) is expected
