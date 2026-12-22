import json
from pathlib import Path

import pytest

from app.core.cities import CITY_CENTRES, normalise_city

RAW = Path(__file__).resolve().parents[2] / "data" / "raw" / "restaurants.json"


def test_centres_match_the_dataset():
    restaurants = json.loads(RAW.read_text())
    assert {r["city"] for r in restaurants} == set(CITY_CENTRES)
    for city, (lat, lng) in CITY_CENTRES.items():
        local = [r for r in restaurants if r["city"] == city]
        assert lat == pytest.approx(sum(r["lat"] for r in local) / len(local), abs=1e-4)
        assert lng == pytest.approx(sum(r["lng"] for r in local) / len(local), abs=1e-4)


@pytest.mark.parametrize(
    ("text", "city"),
    [
        ("mumbai", "Mumbai"),
        ("  PUNE ", "Pune"),
        ("Bangalore", "Bengaluru"),
        ("bombay", "Mumbai"),
        ("New   Delhi", "Delhi"),
        ("Madras", "Chennai"),
        ("poona", "Pune"),
    ],
)
def test_normalise_city(text, city):
    assert normalise_city(text) == city


def test_unknown_city_lists_valid_ones():
    with pytest.raises(ValueError, match="Bengaluru, Chennai, Delhi, Hyderabad, Mumbai, Pune"):
        normalise_city("Kolkata")
