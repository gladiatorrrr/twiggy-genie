"""The cart: one per user, from one restaurant at a time."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.core import ids
from app.core.errors import AppError, ErrorCode
from app.core.guardrails import Extra
from app.models import Cart, CartItem, Dish, User
from app.schemas.cart import CartChange, CartLine, CartResponse
from app.services.catalog import (
    allergy_warnings,
    dish_out,
    hidden_by_name,
    require_orderable,
    restaurant_out,
    restaurant_warnings,
    travel_time,
    untagged,
)


def lock_user(db: Session, user: User) -> None:
    """Make one user's cart and order changes run one at a time, until commit or rollback.

    populate_existing also reloads the profile, so checks never use old allergens.
    """
    query = select(User).where(User.id == user.id).with_for_update()
    db.execute(query.execution_options(populate_existing=True))


def prep_minutes(cart: Cart) -> int:
    """The kitchen cooks everything at once, so the slowest dish decides."""
    return max(item.dish.prep_minutes for item in cart.items)


def cart_eta(cart: Cart, user: User) -> int:
    return prep_minutes(cart) + travel_time(cart.restaurant, user)


def cart_total(cart: Cart) -> int:
    return sum(item.dish.price * item.quantity for item in cart.items)


def is_high_value(total: int) -> bool:
    return total > settings.high_value_limit


def is_over_budget(total: int, user: User) -> bool:
    return user.default_budget is not None and total > user.default_budget


def cart_out(cart: Cart | None, user: User, extra: Extra | None = None) -> CartResponse:
    if cart is None:
        return CartResponse(
            restaurant=None,
            items=[],
            total=0,
            eta_minutes=None,
            default_budget=user.default_budget,
            over_budget=False,
            high_value=False,
            warnings=[],
        )
    total = cart_total(cart)
    hidden = hidden_by_name(cart.restaurant.dishes, user, extra)
    return CartResponse(
        restaurant=restaurant_out(cart.restaurant, user),
        items=[
            CartLine(
                dish=dish_out(item.dish, user),
                quantity=item.quantity,
                line_total=item.dish.price * item.quantity,
            )
            for item in cart.items
        ],
        total=total,
        eta_minutes=cart_eta(cart, user),
        default_budget=user.default_budget,
        over_budget=is_over_budget(total, user),
        high_value=is_high_value(total),
        warnings=restaurant_warnings(cart.restaurant, user) + allergy_warnings(user, extra, hidden),
        untagged=untagged(user, extra, hidden),
    )


def view_cart(db: Session, user: User, extra: Extra | None = None) -> CartResponse:
    return cart_out(db.get(Cart, user.id), user, extra)


def clear_cart(db: Session, user: User) -> CartResponse:
    lock_user(db, user)
    cart = db.get(Cart, user.id)
    if cart is not None:
        db.delete(cart)
    db.commit()
    return cart_out(None, user)


def change_cart(db: Session, user: User, change: CartChange) -> CartResponse:
    lock_user(db, user)
    dish = db.get(Dish, ids.dish_id(change.dish_id))  # d1216, D01216 -> D1216
    if dish is None:
        raise AppError(
            ErrorCode.DISH_NOT_FOUND,
            f"No dish has the id {change.dish_id}. Use an id from get_menu or search_restaurants.",
        )
    cart = db.get(Cart, user.id)
    if change.quantity == 0:
        return remove_dish(db, user, cart, dish)

    extra = change.extra()
    require_orderable(db, user, dish, extra)

    if cart is not None and cart.restaurant_id != dish.restaurant_id:
        if not change.replace_cart:
            raise AppError(
                ErrorCode.DIFFERENT_RESTAURANT,
                f"The cart has food from {cart.restaurant.name}, and an order comes from one "
                f"restaurant. Ask the user if they want to empty it and order from "
                f"{dish.restaurant.name}; if so, try again with replace_cart=true.",
            )
        db.delete(cart)
        db.flush()
        cart = None
    if cart is None:
        cart = Cart(user_id=user.id, restaurant=dish.restaurant)
        db.add(cart)

    item = next((item for item in cart.items if item.dish_id == dish.id), None)
    if item is None:
        item = CartItem(dish_id=dish.id, dish=dish, quantity=0)
        cart.items.append(item)
    new_quantity = change.quantity if change.mode == "set" else item.quantity + change.quantity
    if new_quantity > settings.max_quantity_per_dish:
        raise AppError(
            ErrorCode.QUANTITY_LIMIT,
            f"That would make {new_quantity} of one dish; the limit is "
            f"{settings.max_quantity_per_dish}. Ask the user for a smaller number.",
        )
    item.quantity = new_quantity
    db.commit()
    return view_cart(db, user, extra)


def remove_dish(db: Session, user: User, cart: Cart | None, dish: Dish) -> CartResponse:
    """Removing a dish that is not there is fine: the result is what the user asked for."""
    if cart is not None:
        cart.items = [item for item in cart.items if item.dish_id != dish.id]
        if not cart.items:
            db.delete(cart)
    db.commit()
    return view_cart(db, user)
