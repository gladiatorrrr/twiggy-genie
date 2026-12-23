"""The web app's home screen prompts (frontend/src/lib/suggestions.json) only suggest what the
user's city has. "Biryani for two under ₹700" found nothing in Bengaluru, which has no biryani."""

import json
from pathlib import Path

import pytest

from app.core.cities import CITY_CENTRES
from app.services.catalog import city_dishes, matches_query

SUGGESTIONS = json.loads(
    (Path(__file__).parents[2] / "frontend/src/lib/suggestions.json").read_text(encoding="utf-8")
)


def finds_a_dish(db, city: str, check: dict) -> bool:
    return any(
        ("query" not in check or matches_query(dish, check["query"]))
        and dish.price <= check.get("max_price", dish.price)
        and dish.spice_level >= check.get("min_spice", 0)
        for dish in city_dishes(db, city)
    )


def test_every_city_has_its_own_prompts():
    assert set(SUGGESTIONS["cities"]) == set(CITY_CENTRES)


@pytest.mark.parametrize("city", sorted(CITY_CENTRES))
def test_each_prompt_finds_a_dish_in_its_city(db, city):
    prompts = [*SUGGESTIONS["cities"][city], *SUGGESTIONS["common"].values(),
               *SUGGESTIONS["fallback"]]  # fmt: skip
    for prompt in prompts:
        if prompt["check"] is not None:
            assert finds_a_dish(db, city, prompt["check"]), (city, prompt["text"])


def test_the_check_would_catch_biryani_in_bengaluru(db):
    assert not finds_a_dish(db, "Bengaluru", {"query": "biryani", "max_price": 350})
