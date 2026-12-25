"""The safety check for one dish and one user. Search, menu, cart and orders all use it.

The rules are the user's profile plus, optionally, Extra: allergies or a diet stated somewhere
else, such as in a chat. Extra can only tighten. Its allergens are added to the profile's, and
the stricter of the two diets applies, so a chat saying "nonveg" never loosens a veg profile.
"""

from dataclasses import dataclass
from typing import NamedTuple

from app.core.allergens import Allergen, parse_allergens
from app.core.diet import Diet, dish_allowed_for_diet
from app.core.errors import ErrorCode
from app.core.ingredients import in_dish_name
from app.models import Dish, User

ALLERGEN_NOTE = (
    "Allergens come from restaurant tags and may be incomplete. Tell users with allergies to "
    "check with the restaurant."
)

# Each diet allows a subset of the dishes the next one allows: jain < veg < eggetarian < nonveg.
STRICTNESS = {Diet.NONVEG: 0, Diet.EGGETARIAN: 1, Diet.VEG: 2, Diet.JAIN: 3}


def stricter(first: Diet, second: Diet | None) -> Diet:
    if second is None:
        return first
    return max(first, second, key=STRICTNESS.__getitem__)


@dataclass(frozen=True)
class Extra:
    """Tighten-only additions to a profile. Never stored; passed with each call."""

    allergens: frozenset[Allergen] = frozenset()
    other_allergens: tuple[str, ...] = ()  # not tagged: judged by dish names, and warned about
    diet: Diet | None = None

    @classmethod
    def parse(cls, allergens: list[str] | None, diet: Diet | None) -> "Extra | None":
        """From tool or API input. None when there is nothing to add."""
        known, other = parse_allergens(allergens or [])
        if not known and not other and diet is None:
            return None
        return cls(frozenset(known), tuple(other), Diet(diet) if diet else None)


class Rules(NamedTuple):
    """What applies to one user right now: the profile, tightened by Extra."""

    diet: Diet
    allergens: frozenset[Allergen]
    other_allergens: tuple[str, ...]


def rules_for(user: User, extra: Extra | None = None) -> Rules:
    extra = extra or Extra()
    others = tuple(dict.fromkeys([*user.other_allergens, *extra.other_allergens]))
    return Rules(
        stricter(user.diet, extra.diet),
        frozenset(user.allergens) | extra.allergens,
        others,
    )


class Block(NamedTuple):
    code: ErrorCode
    message: str
    by_name: bool = False  # an untagged allergy, judged by the dish's name (C44)
    why: tuple[str, ...] = ()  # the rule itself: ("peanut",) or ("jain diet",)


def evaluate_dish_for_user(dish: Dish, user: User, extra: Extra | None = None) -> list[Block]:
    """Why this user must not get this dish. An empty list means it is allowed."""
    rules = rules_for(user, extra)
    blocks = []
    unsafe = sorted(dish.all_allergens & rules.allergens)
    if unsafe:
        message = f"{dish.display_name} contains {', '.join(unsafe)}, which the user is allergic to"
        blocks.append(Block(ErrorCode.ALLERGEN_BLOCKED, message, why=tuple(map(str, unsafe))))
    if by_name := in_dish_name(dish.display_name, rules.other_allergens):
        message = (
            f"{dish.display_name} may contain {', '.join(by_name)}, judging by its name; the user "
            "is allergic to it and restaurants do not tag it"
        )
        blocks.append(Block(ErrorCode.ALLERGEN_BLOCKED, message, True, tuple(by_name)))
    if not dish_allowed_for_diet(rules.diet, dish.veg_type, dish.jain_friendly):
        message = f"{dish.display_name} does not fit the user's {rules.diet} diet"
        blocks.append(Block(ErrorCode.DIET_BLOCKED, message, why=(f"{rules.diet} diet",)))
    return blocks
