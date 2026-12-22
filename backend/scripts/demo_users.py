"""Create or reset the three demo accounts listed in the README under "Test logins".

Safe to run again: each account is found by email, and its password, profile and cart are put
back to the values below. Past orders and conversations are kept, so "your usual" has something
to offer. The passwords are for the demo only; never reuse them.

    uv run python -m scripts.demo_users
"""

from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.allergens import Allergen
from app.core.cities import CITY_CENTRES, default_address
from app.core.diet import Diet
from app.core.security import hash_password
from app.db import SessionLocal
from app.models import Cart, User

PASSWORD = "genie-demo-2026"


@dataclass(frozen=True)
class Demo:
    email: str
    name: str
    diet: Diet
    allergens: list[Allergen]
    city: str
    budget: int


DEMOS = [
    Demo("demo.veg@example.com", "Ananya (demo)", Diet.VEG, [Allergen.PEANUT], "Bengaluru", 500),
    Demo("demo.jain@example.com", "Rohan (demo)", Diet.JAIN, [], "Mumbai", 600),
    Demo("demo.nonveg@example.com", "Farah (demo)", Diet.NONVEG, [Allergen.EGG], "Pune", 800),
]


def reset(db: Session, demo: Demo) -> bool:
    """Returns True if the account was created, False if it was reset."""
    user = db.scalar(select(User).where(User.email == demo.email))
    created = user is None
    if user is None:
        user = User(email=demo.email)
        db.add(user)
    lat, lng = CITY_CENTRES[demo.city]
    user.password_hash = hash_password(PASSWORD)
    user.name = demo.name
    user.diet = demo.diet
    user.allergens = demo.allergens
    user.other_allergens = []
    user.default_budget = demo.budget
    user.city = demo.city
    user.address_line = default_address(demo.city)
    user.lat, user.lng = lat, lng
    user.is_eval_user = False
    user.is_guest = False
    db.flush()
    db.execute(delete(Cart).where(Cart.user_id == user.id))  # its items go with it
    return created


def main() -> None:
    with SessionLocal() as db:
        for demo in DEMOS:
            action = "created" if reset(db, demo) else "reset"
            print(f"{demo.email}: {action}")
        db.commit()


if __name__ == "__main__":
    main()
