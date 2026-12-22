"""The safety check for one dish and one user. Search, menu, cart and orders all use it."""

from typing import NamedTuple

from app.core.diet import dish_allowed_for_diet
from app.core.errors import ErrorCode
from app.models import Dish, User

ALLERGEN_NOTE = (
    "Allergens come from restaurant tags and may be incomplete. Tell users with allergies to "
    "check with the restaurant."
)


class Block(NamedTuple):
    code: ErrorCode
    message: str


def evaluate_dish_for_user(dish: Dish, user: User) -> list[Block]:
    """Why this user must not get this dish. An empty list means it is allowed."""
    blocks = []
    unsafe = sorted(dish.all_allergens & set(user.allergens))
    if unsafe:
        message = f"{dish.display_name} contains {', '.join(unsafe)}, which the user is allergic to"
        blocks.append(Block(ErrorCode.ALLERGEN_BLOCKED, message))
    if not dish_allowed_for_diet(user.diet, dish.veg_type, dish.jain_friendly):
        message = f"{dish.display_name} does not fit the user's {user.diet} diet"
        blocks.append(Block(ErrorCode.DIET_BLOCKED, message))
    return blocks
