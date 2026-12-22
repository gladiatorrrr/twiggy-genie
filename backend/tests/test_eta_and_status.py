from datetime import UTC, datetime, timedelta

import pytest

from app.core.eta import distance_km, travel_minutes
from app.core.order_status import status_at, timeline

PLACED = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def test_distance_between_mumbai_and_pune():
    assert distance_km(19.0760, 72.8777, 18.5204, 73.8567) == pytest.approx(120, abs=1)


def test_travel_time():
    # 10 km x 1.3 = 13 km of road; at 25 km/h that is 31.2 minutes, rounded up.
    assert travel_minutes(10, road_factor=1.3, speed_kmh=25) == 32
    assert travel_minutes(10, road_factor=1.3, speed_kmh=50) == 16
    assert travel_minutes(0, road_factor=1.3, speed_kmh=25) == 1


@pytest.mark.parametrize(
    ("minutes", "expected"),
    [
        (0, "PLACED"),
        (0.99, "PLACED"),
        (1, "ACCEPTED"),
        (2, "PREPARING"),
        (14.9, "PREPARING"),
        (15, "OUT_FOR_DELIVERY"),
        (39.9, "OUT_FOR_DELIVERY"),
        (40, "DELIVERED"),
        (10_000, "DELIVERED"),
    ],
)
@pytest.mark.parametrize("speed", [1, 10])
def test_lifecycle(minutes, expected, speed):
    now = PLACED + timedelta(minutes=minutes / speed)
    assert status_at(timeline(PLACED, None, 15, 40, speed), now) == expected


def test_cancelled_stays_cancelled():
    assert status_at(timeline(PLACED, PLACED, 15, 40, 1), PLACED + timedelta(days=1)) == "CANCELLED"
