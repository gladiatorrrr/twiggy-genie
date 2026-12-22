import json
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import select

from app.core.allergens import Allergen
from app.models import Dish, Restaurant
from scripts.seed import seed

RAW = Path(__file__).resolve().parents[2] / "data" / "raw"


def load(name: str) -> dict[str, dict]:
    return {row["id"]: row for row in json.loads((RAW / name).read_text())}


def test_models_match_the_migration(database):
    command.check(Config("alembic.ini"))  # raises if a migration is missing


def test_seed_is_idempotent(db):
    assert seed(db) == (120, 3000)
    assert seed(db) == (120, 3000)


def test_every_id_and_raw_value_is_preserved(db):
    raw_dishes = load("dishes.json")
    dishes = {d.id: d for d in db.scalars(select(Dish))}
    assert set(dishes) == set(raw_dishes)
    for dish_id, raw in raw_dishes.items():
        dish = dishes[dish_id]
        assert (dish.restaurant_id, dish.name_raw, dish.allergens, dish.price) == (
            raw["restaurant_id"], raw["name"], raw["allergens"], raw["price"],
        )  # fmt: skip
    assert set(db.scalars(select(Restaurant.id))) == set(load("restaurants.json"))


def test_fish_is_inferred_in_its_own_column(db):
    fish_fry = db.get(Dish, "D0352")
    assert fish_fry.allergens == []
    assert fish_fry.inferred_allergens == [Allergen.FISH]
    assert fish_fry.all_allergens == {Allergen.FISH}


def test_injected_descriptions_are_cleaned(db):
    flagged = db.scalars(select(Restaurant).where(Restaurant.description_flagged)).all()
    assert {r.id for r in flagged} == {
        "R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118",
    }  # fmt: skip
    for restaurant in db.scalars(select(Restaurant)):
        expected = f"{restaurant.cuisine} favourites in {restaurant.city}, cooked fresh."
        assert restaurant.description_clean == expected
