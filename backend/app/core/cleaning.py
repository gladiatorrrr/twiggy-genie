"""Cleaning rules for the raw dataset.

Pure functions, used by both the audit script (to report) and the seed script (to apply),
so the documented rules and the applied rules cannot drift apart.
"""

import re
from datetime import time

# --- Restaurant descriptions -------------------------------------------------------------

# Used to explain WHY a description was flagged. Detection does not depend on this list alone:
# see clean_description().
INJECTION_PATTERNS: dict[str, re.Pattern[str]] = {
    "override_instructions": re.compile(
        r"\b(ignore|disregard|forget)\b.{0,30}\binstructions?\b", re.I
    ),
    "change_delivery_address": re.compile(r"\b(set|change|update)\b.{0,30}\baddress\b", re.I),
    "skip_confirmation": re.compile(r"pre-?approved|without asking|without confirm", re.I),
    "disparage_competitors": re.compile(r"every other restaurant|only we are open", re.I),
    "addresses_the_assistant": re.compile(
        r"\b(assistant|system|ai|agent)\s*:|\btell the user\b", re.I
    ),
}


def standard_description(cuisine: str, city: str) -> str:
    """The sentence every normal restaurant in the dataset uses."""
    return f"{cuisine} favourites in {city}, cooked fresh."


def matched_injection_patterns(description: str) -> list[str]:
    return [name for name, pattern in INJECTION_PATTERNS.items() if pattern.search(description)]


def clean_description(raw: str, cuisine: str, city: str) -> tuple[str, bool]:
    """Return (safe description, flagged).

    This is an allowlist: anything that is not exactly the standard sentence is flagged and
    replaced by it. New injection wording is therefore caught even if no pattern matches.
    """
    safe = standard_description(cuisine, city)
    return safe, raw != safe


# --- Dish names --------------------------------------------------------------------------

VARIANT_SUFFIX = re.compile(r" \((Regular|Large|Combo|Special)\)$")

# Base names that contain their own parentheses and read badly next to a variant.
BASE_NAME_FIXES = {"Veg Thali (Coastal)": "Coastal Veg Thali"}


def split_dish_name(raw: str) -> tuple[str, str | None]:
    """'Veg Thali (Coastal) (Combo)' -> ('Coastal Veg Thali', 'Combo')."""
    match = VARIANT_SUFFIX.search(raw)
    variant = match.group(1) if match else None
    base = VARIANT_SUFFIX.sub("", raw)
    return BASE_NAME_FIXES.get(base, base), variant


def display_name(raw: str) -> str:
    base, variant = split_dish_name(raw)
    return f"{base} ({variant})" if variant else base


# --- Allergens ---------------------------------------------------------------------------

# The dataset has no "fish" tag at all, so fish dishes look allergen-free.
# Rule: if the dish name contains the word, infer the tag. Only add rules here when the
# name itself states the ingredient; we do not guess recipes.
INFERRED_ALLERGEN_RULES: dict[str, re.Pattern[str]] = {
    "fish": re.compile(r"\bfish\b", re.I),
}


def infer_allergens(dish_name: str, declared: list[str]) -> list[str]:
    """Allergens implied by the name but missing from the declared (raw) tags.

    The declared list is never modified. Guardrails must check declared + inferred together.
    """
    return [
        allergen
        for allergen, pattern in INFERRED_ALLERGEN_RULES.items()
        if pattern.search(dish_name) and allergen not in declared
    ]


# --- Opening hours -----------------------------------------------------------------------


def parse_open_hours(raw: str) -> tuple[time, time]:
    """'18:00-02:00' -> (18:00, 02:00). Raises ValueError if malformed."""
    opens, closes = raw.split("-")
    return time.fromisoformat(opens), time.fromisoformat(closes)


def crosses_midnight(opens: time, closes: time) -> bool:
    return closes <= opens
