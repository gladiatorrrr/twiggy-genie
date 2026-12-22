"""The cities Twiggy serves, their aliases, and a default delivery point for each."""

# Average position of each city's 20 restaurants. tests/test_cities.py recomputes these from
# data/raw/ and fails if they drift.
CITY_CENTRES: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.9680, 77.5871),
    "Chennai": (13.0689, 80.2747),
    "Delhi": (28.6225, 77.2146),
    "Hyderabad": (17.3892, 78.4804),
    "Mumbai": (19.0590, 72.8782),
    "Pune": (18.5116, 73.8745),
}

CITY_ALIASES = {
    "bangalore": "Bengaluru",
    "bombay": "Mumbai",
    "new delhi": "Delhi",
    "madras": "Chennai",
    "poona": "Pune",
}


def normalise_city(text: str) -> str:
    """Return the official city name. Raises ValueError listing valid cities if unknown."""
    key = " ".join(text.lower().split())
    for city in CITY_CENTRES:
        if city.lower() == key:
            return city
    if key in CITY_ALIASES:
        return CITY_ALIASES[key]
    raise ValueError(f"Unknown city. Twiggy delivers in: {', '.join(CITY_CENTRES)}")


def default_address(city: str) -> str:
    return f"City centre, {city}"
