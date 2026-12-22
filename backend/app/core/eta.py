"""Travel time from the restaurant to the user. The assumptions are settings in app/config.py."""

from math import asin, ceil, cos, radians, sin, sqrt

EARTH_DIAMETER_KM = 12_742


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Straight-line distance between two points on Earth (haversine formula)."""
    d_lat = radians(lat2 - lat1)
    d_lng = radians(lng2 - lng1)
    h = sin(d_lat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(d_lng / 2) ** 2
    return EARTH_DIAMETER_KM * asin(sqrt(h))


def travel_minutes(distance: float, road_factor: float, speed_kmh: float) -> int:
    """Rounded up, and at least one minute."""
    return max(1, ceil(distance * road_factor / speed_kmh * 60))
