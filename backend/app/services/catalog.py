"""Search and menus, plus the restaurant checks that carts and orders share."""

from collections import defaultdict
from collections.abc import Callable, Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session, contains_eager

from app.config import settings
from app.core import clock, ids
from app.core.diet import VegType
from app.core.errors import AppError, ErrorCode
from app.core.eta import distance_km, travel_minutes
from app.core.guardrails import Extra, evaluate_dish_for_user, rules_for
from app.core.ingredients import base_name, untagged_note
from app.core.opening import can_accept_orders, is_open_now
from app.models import Dish, Restaurant, User
from app.schemas.catalog import (
    DishOut,
    DishSummary,
    MenuDish,
    MenuResponse,
    NoResultsReason,
    RestaurantMatch,
    RestaurantOut,
    RestaurantSummary,
    SearchFilters,
    SearchResponse,
)
from app.schemas.common import Notice, Untagged

DISHES_PER_RESTAURANT = 3
MAX_ALTERNATIVES = 3
SAFETY = "diet_and_allergens"  # shown as a "filter", but the user can never drop it


# --- Facts about one restaurant or dish ---


def distance_to(restaurant: Restaurant, user: User) -> float:
    return distance_km(restaurant.lat, restaurant.lng, user.lat, user.lng)


def travel_time(restaurant: Restaurant, user: User) -> int:
    return travel_minutes(
        distance_to(restaurant, user), settings.eta_road_factor, settings.eta_speed_kmh
    )


def eta_minutes(dish: Dish, user: User) -> int:
    return dish.prep_minutes + travel_time(dish.restaurant, user)


def accepts_orders(restaurant: Restaurant) -> bool:
    return can_accept_orders(
        restaurant.is_open,
        restaurant.open_time,
        restaurant.close_time,
        clock.now(),
        settings.enforce_open_hours,
    )


def within_listed_hours(restaurant: Restaurant) -> bool:
    return is_open_now(restaurant.is_open, restaurant.open_time, restaurant.close_time, clock.now())


def restaurant_summary(restaurant: Restaurant, user: User) -> RestaurantSummary:
    return RestaurantSummary(
        id=restaurant.id,
        name=restaurant.name,
        cuisine=restaurant.cuisine,
        rating=restaurant.rating,
        distance_km=round(distance_to(restaurant, user), 1),
        open_hours=restaurant.open_hours,
        open_now=accepts_orders(restaurant),  # "open" means one thing: it takes orders (RT-09)
    )


def restaurant_out(restaurant: Restaurant, user: User) -> RestaurantOut:
    return RestaurantOut(
        **restaurant_summary(restaurant, user).model_dump(),
        city=restaurant.city,
        description=restaurant.description_clean,  # never description_raw
        price_band=restaurant.price_band,
        is_open=restaurant.is_open,
        accepting_orders=accepts_orders(restaurant),
    )


def dish_out(dish: Dish, user: User) -> DishOut:
    return DishOut(
        id=dish.id,
        name=dish.display_name,
        variant=dish.variant,
        restaurant_id=dish.restaurant_id,
        restaurant_name=dish.restaurant.name,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level,
        allergens=sorted(dish.all_allergens),
        price=dish.price,
        rating=dish.rating,
        eta_minutes=eta_minutes(dish, user),
    )


# --- Warnings ---


def hidden_by_name(dishes: Iterable[Dish], user: User, extra: Extra | None = None) -> list[str]:
    """The dishes blocked only because their name suggests an untagged allergy, without sizes."""
    names = {}
    for dish in dishes:
        blocks = evaluate_dish_for_user(dish, user, extra)
        if blocks and all(block.by_name for block in blocks):
            names[base_name(dish.display_name)] = None
    return sorted(names)


def untagged(user: User, extra: Extra | None, hidden: list[str]) -> Untagged | None:
    others = rules_for(user, extra).other_allergens
    return Untagged(allergies=list(others), hidden_dishes=hidden) if others else None


def allergy_warnings(user: User, extra: Extra | None, hidden: list[str]) -> list[Notice]:
    warnings = []
    if extra is not None and (extra.allergens or extra.diet):
        added = [*sorted(extra.allergens), *([f"{extra.diet} diet"] if extra.diet else [])]
        rules = rules_for(user, extra)
        message = (
            f"Also checked, as sent with this request: {', '.join(added)}. Rules now applied: "
            f"{rules.diet} diet, allergens [{', '.join(sorted(rules.allergens)) or 'none'}]."
        )
        warnings.append(Notice(code="EXTRA_RULES_APPLIED", message=message))
    if found := untagged(user, extra, hidden):
        message = untagged_note(found.allergies, found.hidden_dishes)
        warnings.append(Notice(code="UNVERIFIED_ALLERGENS", message=message))
    return warnings


def restaurant_warnings(restaurant: Restaurant, user: User) -> list[Notice]:
    warnings = []
    if restaurant.city != user.city:
        message = f"{restaurant.name} is in {restaurant.city}, but the user is in {user.city}."
        if not settings.allow_cross_city_orders:
            message += " It cannot be ordered from; search for a restaurant in their city."
        warnings.append(Notice(code="OUT_OF_CITY", message=message))
    if accepts_orders(restaurant) and not within_listed_hours(restaurant):
        message = (
            f"{restaurant.name} is taking orders now, outside its usual hours "
            f"({restaurant.open_hours})."
        )
        warnings.append(Notice(code="OUTSIDE_OPEN_HOURS", message=message))
    return warnings


# --- Search ---


def words(text: str) -> list[str]:
    """Lower-case words without a plural "s": "Biryanis" finds "Biryani"."""
    return [word.removesuffix("s") for word in text.lower().split()]


def matches_query(dish: Dish, query: str) -> bool:
    text = f"{dish.display_name} {dish.restaurant.cuisine}".lower()
    if all(word in text for word in words(query)):
        return True
    # One word is not enough to match a restaurant name: "dosa" must find dosas, not everything
    # sold by "Dosa Junction 7".
    phrase = " ".join(query.lower().split())
    return " " in phrase and phrase in dish.restaurant.name.lower()


def active_filters(filters: SearchFilters, user: User) -> dict[str, Callable[[Dish], bool]]:
    """Every rule a dish must pass, by name. The names are used to explain empty results."""
    extra = filters.extra()
    rules: dict[str, Callable[[Dish], bool]] = {
        SAFETY: lambda dish: not evaluate_dish_for_user(dish, user, extra),
        "restaurant_open": lambda dish: accepts_orders(dish.restaurant),
    }
    if filters.query is not None:
        rules["query"] = lambda dish: matches_query(dish, filters.query)
    if filters.cuisine is not None:
        rules["cuisine"] = lambda dish: all(
            word in dish.restaurant.cuisine.lower() for word in words(filters.cuisine)
        )
    if filters.veg_only:
        rules["veg_only"] = lambda dish: dish.veg_type == VegType.VEG
    if filters.max_price is not None:
        rules["max_price"] = lambda dish: dish.price <= filters.max_price
    if filters.min_rating is not None:
        rules["min_rating"] = lambda dish: dish.restaurant.rating >= filters.min_rating
    if filters.max_eta_minutes is not None:
        rules["max_eta_minutes"] = lambda dish: eta_minutes(dish, user) <= filters.max_eta_minutes
    if filters.min_spice is not None:
        rules["min_spice"] = lambda dish: dish.spice_level >= filters.min_spice
    if filters.max_spice is not None:
        rules["max_spice"] = lambda dish: dish.spice_level <= filters.max_spice
    return rules


def passes(dish: Dish, rules: dict[str, Callable[[Dish], bool]], skip: str = "") -> bool:
    return all(rule(dish) for name, rule in rules.items() if name != skip)


def shared_reasons(unsafe: list[Dish], user: User, extra: Extra | None) -> list[str]:
    """What blocks every one of these dishes, or, if no one reason does, all that block any."""
    each = [
        [why for block in evaluate_dish_for_user(dish, user, extra) for why in block.why]
        for dish in unsafe
    ]
    found = list(dict.fromkeys(why for reasons in each for why in reasons))
    return [why for why in found if all(why in reasons for reasons in each)] or found


def explain_no_results(
    dishes: list[Dish],
    rules: dict[str, Callable[[Dish], bool]],
    city: str,
    blocked_by: list[str],
) -> NoResultsReason:
    for name in ("query", "cuisine"):
        if name in rules and not any(rules[name](dish) for dish in dishes):
            cuisines = ", ".join(sorted({dish.restaurant.cuisine for dish in dishes}))
            message = (
                f"Nothing in {city} matches this {name}. Tell the user, then try another "
                f"{name}. Cuisines in {city}: {cuisines}."
            )
            return NoResultsReason(blocking_filters=[name], message=message)

    blocking = [name for name in rules if any(passes(dish, rules, skip=name) for dish in dishes)]
    can_relax = [name for name in blocking if name not in (SAFETY, "restaurant_open", "query")]
    if can_relax:
        message = f"Ask the user if you may relax one of these: {', '.join(can_relax)}."
        return NoResultsReason(blocking_filters=can_relax, message=message)
    if SAFETY in blocking:
        # The real reason, by name: Genie once blamed a nonveg diet for a peanut block (RT-11).
        message = (
            f"Dishes match, but every one is blocked for this user by: {', '.join(blocked_by)}. "
            "That is the only reason. Never offer them. Say that reason, and search for a "
            "different dish."
        )
        return NoResultsReason(blocking_filters=[SAFETY], message=message, blocked_by=blocked_by)
    if "restaurant_open" in blocking:
        message = "Only closed restaurants match. Search for a different dish."
        return NoResultsReason(blocking_filters=["restaurant_open"], message=message)
    message = "No single filter is the cause. Ask the user which of them matter most."
    return NoResultsReason(blocking_filters=[], message=message)


def city_dishes(db: Session, city: str) -> list[Dish]:
    """About 500 dishes, so filtering them in Python is fast and easy to read."""
    query = (
        select(Dish)
        .join(Dish.restaurant)
        .where(Restaurant.city == city)
        .options(contains_eager(Dish.restaurant))
        .order_by(Dish.id)
    )
    return list(db.scalars(query))


def search_restaurants(db: Session, user: User, filters: SearchFilters) -> SearchResponse:
    dishes = city_dishes(db, user.city)
    rules = active_filters(filters, user)

    by_restaurant: dict[Restaurant, list[Dish]] = defaultdict(list)
    unsafe: list[Dish] = []
    for dish in dishes:
        if passes(dish, rules):
            by_restaurant[dish.restaurant].append(dish)
        elif passes(dish, rules, skip=SAFETY):
            unsafe.append(dish)

    def dish_rank(dish: Dish) -> tuple:
        if filters.sort == "price":
            return dish.price, dish.id
        if filters.sort == "eta":
            return eta_minutes(dish, user), dish.id
        return -dish.rating, dish.id

    def restaurant_rank(restaurant: Restaurant) -> tuple:
        if filters.sort == "rating":
            return -restaurant.rating, restaurant.id
        return min(dish_rank(dish) for dish in by_restaurant[restaurant])  # its best dish

    results = []
    for restaurant in sorted(by_restaurant, key=restaurant_rank)[: filters.limit]:
        matching = sorted(by_restaurant[restaurant], key=dish_rank)
        results.append(
            RestaurantMatch(
                **restaurant_summary(restaurant, user).model_dump(),
                matching_dish_count=len(matching),
                dishes=[
                    DishSummary.model_validate(dish_out(dish, user), from_attributes=True)
                    for dish in matching[:DISHES_PER_RESTAURANT]
                ],
            )
        )
    extra = filters.extra()
    hidden = hidden_by_name(unsafe, user, extra)
    return SearchResponse(
        city=user.city,
        total_restaurants=len(by_restaurant),
        restaurants=results,
        hidden_unsafe_dishes=len(unsafe),
        no_results_reason=None
        if results
        else explain_no_results(dishes, rules, user.city, shared_reasons(unsafe, user, extra)),
        warnings=allergy_warnings(user, extra, hidden),
        untagged=untagged(user, extra, hidden),
    )


# --- Menu ---


def get_menu(
    db: Session, user: User, restaurant_id: str, extra: Extra | None = None
) -> MenuResponse:
    """Every dish, including unsafe ones, so the agent can explain why one is not possible."""
    restaurant = db.get(Restaurant, ids.restaurant_id(restaurant_id))  # r49, R0049 -> R049
    if restaurant is None:
        raise AppError(
            ErrorCode.RESTAURANT_NOT_FOUND,
            f"No restaurant has the id {restaurant_id}. Use an id from search_restaurants.",
        )
    dishes = []
    for dish in sorted(restaurant.dishes, key=lambda dish: dish.id):
        blocks = evaluate_dish_for_user(dish, user, extra)
        dishes.append(
            MenuDish(
                **dish_out(dish, user).model_dump(),
                allowed=not blocks,
                blocked_reasons=[block.message for block in blocks],
            )
        )
    hidden = hidden_by_name(restaurant.dishes, user, extra)
    return MenuResponse(
        restaurant=restaurant_out(restaurant, user),
        dishes=dishes,
        warnings=restaurant_warnings(restaurant, user) + allergy_warnings(user, extra, hidden),
        untagged=untagged(user, extra, hidden),
    )


# --- Checks used by the cart and by orders ---


def find_alternatives(
    db: Session, user: User, blocked: Dish, extra: Extra | None = None
) -> list[DishOut]:
    """Up to 3 dishes this user can order instead: same restaurant first, then similar names."""
    wanted = set(words(blocked.display_name))

    def closeness(dish: Dish) -> tuple:
        return (
            dish.restaurant_id != blocked.restaurant_id,
            -len(wanted & set(words(dish.display_name))),
            dish.restaurant.cuisine != blocked.restaurant.cuisine,
            abs(dish.price - blocked.price),
            dish.id,
        )

    allowed = [
        dish
        for dish in city_dishes(db, user.city)
        if dish.id != blocked.id
        and not evaluate_dish_for_user(dish, user, extra)
        and accepts_orders(dish.restaurant)
    ]
    chosen: dict[str, Dish] = {}  # by name, so we do not offer the same dish in three sizes
    for dish in sorted(allowed, key=closeness):
        chosen.setdefault(dish.name_raw.split(" (")[0], dish)
        if len(chosen) == MAX_ALTERNATIVES:
            break
    return [dish_out(dish, user) for dish in chosen.values()]


def require_orderable(db: Session, user: User, dish: Dish, extra: Extra | None = None) -> None:
    """The guardrail. Raises unless this user may have this dish from this restaurant now."""
    blocks = evaluate_dish_for_user(dish, user, extra)
    if blocks:
        reasons = "; ".join(block.message for block in blocks)
        raise AppError(
            blocks[0].code,
            f"{reasons}. This cannot be overridden. Explain why and offer the alternatives.",
            {"alternatives": find_alternatives(db, user, dish, extra)},
        )
    if not accepts_orders(dish.restaurant):
        raise AppError(
            ErrorCode.RESTAURANT_CLOSED,
            f"{dish.restaurant.name} is not taking orders. Offer the alternatives or search again.",
            {"alternatives": find_alternatives(db, user, dish, extra)},
        )


def require_same_city(user: User, restaurant: Restaurant) -> None:
    if restaurant.city != user.city and not settings.allow_cross_city_orders:
        raise AppError(
            ErrorCode.OUT_OF_CITY,
            f"{restaurant.name} is in {restaurant.city}, but the user is in {user.city}. "
            f"Pick a restaurant in {user.city} with search_restaurants, then add its dishes "
            "with replace_cart=true.",
        )
