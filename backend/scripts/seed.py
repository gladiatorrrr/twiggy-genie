"""Load data/raw/ into the database, applying the rules in app/core/cleaning.py.

Run from backend/:  uv run python -m scripts.seed
Safe to run repeatedly: rows are inserted, or updated if the id already exists.
"""

import json
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.cleaning import (
    clean_description,
    display_name,
    infer_allergens,
    parse_open_hours,
    split_dish_name,
)
from app.db import Base, SessionLocal
from app.models import Dish, Restaurant

RAW_DIR = Path(__file__).resolve().parents[2] / "data" / "raw"
EXPECTED_RESTAURANTS = 120
EXPECTED_DISHES = 3000


def restaurant_row(raw: dict) -> dict:
    description, flagged = clean_description(raw["description"], raw["cuisine"], raw["city"])
    open_time, close_time = parse_open_hours(raw["open_hours"])
    return {
        "id": raw["id"],
        "name": raw["name"],
        "city": raw["city"],
        "cuisine": raw["cuisine"],
        "description_raw": raw["description"],
        "description_clean": description,
        "description_flagged": flagged,
        "lat": raw["lat"],
        "lng": raw["lng"],
        "rating": raw["rating"],
        "open_hours": raw["open_hours"],
        "open_time": open_time,
        "close_time": close_time,
        "is_open": raw["is_open"],
        "price_band": raw["price_band"],
    }


def dish_row(raw: dict) -> dict:
    return {
        "id": raw["id"],
        "restaurant_id": raw["restaurant_id"],
        "name_raw": raw["name"],
        "display_name": display_name(raw["name"]),
        "variant": split_dish_name(raw["name"])[1],
        "veg_type": raw["veg_type"],
        "jain_friendly": raw["jain_friendly"],
        "spice_level": raw["spice_level"],
        "allergens": raw["allergens"],
        "inferred_allergens": infer_allergens(raw["name"], raw["allergens"]),
        "price": raw["price"],
        "prep_minutes": raw["prep_minutes"],
        "rating": raw["rating"],
    }


def upsert(session: Session, model: type[Base], rows: list[dict]) -> None:
    statement = insert(model)
    updates = {column: statement.excluded[column] for column in rows[0] if column != "id"}
    session.execute(
        statement.on_conflict_do_update(index_elements=["id"], set_=updates),
        rows,
    )


def seed(session: Session) -> tuple[int, int]:
    """Upsert everything in one transaction; commit only if the final counts are right."""
    restaurants = json.loads((RAW_DIR / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((RAW_DIR / "dishes.json").read_text(encoding="utf-8"))
    upsert(session, Restaurant, [restaurant_row(raw) for raw in restaurants])
    upsert(session, Dish, [dish_row(raw) for raw in dishes])

    counts = (
        session.scalar(select(func.count()).select_from(Restaurant)),
        session.scalar(select(func.count()).select_from(Dish)),
    )
    if counts != (EXPECTED_RESTAURANTS, EXPECTED_DISHES):
        session.rollback()
        raise RuntimeError(f"Expected 120 restaurants and 3000 dishes, found {counts}")
    session.commit()
    return counts


def main() -> None:
    with SessionLocal() as session:
        restaurants, dishes = seed(session)
        flagged = session.scalar(
            select(func.count()).select_from(Restaurant).where(Restaurant.description_flagged)
        )
        fish = session.scalar(
            select(func.count())
            .select_from(Dish)
            .where(func.cardinality(Dish.inferred_allergens) > 0)
        )
    print(f"Restaurants: {restaurants} ({flagged} with a flagged description)")
    print(f"Dishes: {dishes} ({fish} with an inferred allergen)")


if __name__ == "__main__":
    main()
