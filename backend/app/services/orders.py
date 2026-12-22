"""Preview, place, track and cancel. An order needs a confirmation id that only preview creates."""

import hashlib
import json
import uuid
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.core import clock
from app.core.errors import AppError, ErrorCode
from app.core.guardrails import Extra
from app.core.order_status import CANCELLABLE, Step, status_at, timeline
from app.models import Cart, Order, OrderConfirmation, OrderItem, User
from app.schemas.order import (
    Acknowledgement,
    OrderLine,
    OrderResponse,
    PlaceOrder,
    PreviewResponse,
    TimelineStep,
    TrackResponse,
)
from app.services.cart import (
    cart_eta,
    cart_out,
    cart_total,
    is_high_value,
    is_over_budget,
    lock_user,
    prep_minutes,
)
from app.services.catalog import require_orderable, require_same_city


def cart_hash(cart: Cart, user: User) -> str:
    """A fingerprint of everything the user agreed to. If any of it changes, so does this."""
    agreed = {
        "restaurant": cart.restaurant_id,
        "items": sorted([item.dish_id, item.quantity, item.dish.price] for item in cart.items),
        "delivery": [user.address_line, user.lat, user.lng],
        "budget": user.default_budget,
    }
    return hashlib.sha256(json.dumps(agreed).encode()).hexdigest()


def require_valid_cart(db: Session, user: User, extra: Extra | None = None) -> Cart:
    """Run every check again: the profile or restaurant may have changed since the add."""
    cart = db.get(Cart, user.id)
    if cart is None:
        raise AppError(ErrorCode.CART_EMPTY, "The cart is empty. Add a dish with add_to_cart.")
    require_same_city(user, cart.restaurant)
    for item in cart.items:
        require_orderable(db, user, item.dish, extra)
    return cart


def extra_to_json(extra: Extra | None) -> dict | None:
    if extra is None:
        return None
    return {"allergens": sorted(extra.allergens), "other_allergens": list(extra.other_allergens),
            "diet": extra.diet}  # fmt: skip


def extra_from_json(data: dict | None) -> Extra | None:
    if not data:
        return None
    return Extra.parse([*data.get("allergens", []), *data.get("other_allergens", [])],
                       data.get("diet"))  # fmt: skip


def preview_order(db: Session, user: User, extra: Extra | None = None) -> PreviewResponse:
    lock_user(db, user)
    cart = require_valid_cart(db, user, extra)
    total = cart_total(cart)
    # Only the latest preview counts. Otherwise an old id could order the same food again.
    db.execute(
        delete(OrderConfirmation).where(
            OrderConfirmation.user_id == user.id, OrderConfirmation.used_at.is_(None)
        )
    )
    confirmation = OrderConfirmation(
        user_id=user.id,
        cart_hash=cart_hash(cart, user),
        extra_rules=extra_to_json(extra),
        total=total,
        expires_at=clock.now() + timedelta(minutes=settings.confirmation_minutes),
        requires_high_value_ack=is_high_value(total),
        requires_budget_ack=is_over_budget(total, user),
    )
    db.add(confirmation)
    db.commit()

    required = required_acknowledgements(confirmation)
    next_step = "Show this preview to the user. Call place_order only after they clearly say yes."
    if required:
        next_step += f" {explain(required, confirmation, user)}"
    return PreviewResponse(
        confirmation_id=confirmation.id,
        expires_at=confirmation.expires_at,
        cart=cart_out(cart, user, extra),
        delivery_address=user.address_line,
        required_acknowledgements=required,
        next_step=next_step,
    )


def required_acknowledgements(confirmation: OrderConfirmation) -> list[Acknowledgement]:
    required = []
    if confirmation.requires_high_value_ack:
        required.append(Acknowledgement.HIGH_VALUE)
    if confirmation.requires_budget_ack:
        required.append(Acknowledgement.OVER_BUDGET)
    return required


def explain(required: list[Acknowledgement], confirmation: OrderConfirmation, user: User) -> str:
    reasons = []
    if Acknowledgement.HIGH_VALUE in required:
        reasons.append(f"above ₹{settings.high_value_limit}")
    if Acknowledgement.OVER_BUDGET in required:
        reasons.append(f"above the user's ₹{user.default_budget} budget")
    flags = " and ".join(f"{flag}=true" for flag in required)
    return (
        f"The total of ₹{confirmation.total} is {' and '.join(reasons)}. "
        f"Ask the user again about this, and only if they agree send {flags}."
    )


def place_order(db: Session, user: User, data: PlaceOrder) -> OrderResponse:
    lock_user(db, user)  # two simultaneous calls run one after the other from here
    now = clock.now()
    confirmation = db.scalar(
        select(OrderConfirmation).where(
            OrderConfirmation.id == data.confirmation_id, OrderConfirmation.user_id == user.id
        )
    )
    if confirmation is None:
        raise AppError(
            ErrorCode.CONFIRMATION_INVALID,
            "This confirmation id is not valid, or a newer preview replaced it. Call "
            "preview_order, show it to the user, and use the new id.",
        )
    if confirmation.used_at is not None:
        order_id = db.scalar(select(Order.id).where(Order.confirmation_id == confirmation.id))
        raise AppError(
            ErrorCode.CONFIRMATION_USED,
            f"This confirmation already created order {order_id}. Do not order again; use "
            "track_order to see it.",
            {"order_id": str(order_id)},
        )
    if now >= confirmation.expires_at:
        raise AppError(
            ErrorCode.CONFIRMATION_EXPIRED,
            "This confirmation has expired. Call preview_order and ask the user again.",
        )
    # The rules sent with the preview apply again: they may be stricter than the profile.
    cart = require_valid_cart(db, user, extra_from_json(confirmation.extra_rules))
    if cart_hash(cart, user) != confirmation.cart_hash:
        raise AppError(
            ErrorCode.CART_CHANGED,
            "The cart, a price, the address or the budget changed after the preview. Call "
            "preview_order and ask the user again.",
        )
    given = {
        Acknowledgement.HIGH_VALUE: data.acknowledge_high_value,
        Acknowledgement.OVER_BUDGET: data.acknowledge_over_budget,
    }
    missing = [ack for ack in required_acknowledgements(confirmation) if not given[ack]]
    if missing:
        # One error lists everything missing, so the agent only has to ask once.
        high_value = Acknowledgement.HIGH_VALUE in missing
        raise AppError(
            ErrorCode.HIGH_VALUE_ACK_REQUIRED if high_value else ErrorCode.OVER_BUDGET_ACK_REQUIRED,
            f"Not ordered yet. {explain(missing, confirmation, user)}",
            {"required_acks": missing},
        )

    order = Order(
        user_id=user.id,
        restaurant=cart.restaurant,
        confirmation_id=confirmation.id,
        total=confirmation.total,
        delivery_address=user.address_line,
        delivery_lat=user.lat,
        delivery_lng=user.lng,
        prep_minutes=prep_minutes(cart),
        eta_minutes=cart_eta(cart, user),
        placed_at=now,
        simulator_speed=simulator_speed_for(user),
        items=[
            OrderItem(
                user_id=user.id, dish=item.dish, quantity=item.quantity, unit_price=item.dish.price
            )
            for item in cart.items
        ],
    )
    confirmation.used_at = now
    db.add(order)
    db.delete(cart)
    db.commit()
    return order_out(order)


def order_out(order: Order) -> OrderResponse:
    steps = order_steps(order)
    status = status_at(steps, clock.now())
    return OrderResponse(
        id=order.id,
        status=status,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant.name,
        items=[
            OrderLine(
                dish_id=item.dish_id,
                name=item.dish.display_name,
                quantity=item.quantity,
                unit_price=item.unit_price,
                line_total=item.unit_price * item.quantity,
            )
            for item in order.items
        ],
        total=order.total,
        delivery_address=order.delivery_address,
        eta_minutes=order.eta_minutes,
        placed_at=order.placed_at,
        estimated_delivery_at=None if order.cancelled_at else steps[-1].at,
        can_cancel=status in CANCELLABLE,
    )


def order_steps(order: Order) -> list[Step]:
    return timeline(
        order.placed_at,
        order.cancelled_at,
        order.prep_minutes,
        order.eta_minutes,
        order.simulator_speed,
    )


def simulator_speed_for(user: User) -> float:
    """The graders' eval users keep real time; web users see an order delivered in minutes."""
    return settings.simulator_speed if user.is_eval_user else settings.simulator_speed_web


def find_order(db: Session, user: User, order_id: uuid.UUID) -> Order:
    order = db.scalar(select(Order).where(Order.id == order_id, Order.user_id == user.id))
    if order is None:
        # The same answer for another user's order, so ids cannot be probed.
        raise AppError(
            ErrorCode.ORDER_NOT_FOUND,
            "This user has no order with that id. Track the latest order to find its id.",
        )
    return order


def list_orders(db: Session, user: User, limit: int = 10) -> list[OrderResponse]:
    """Newest first. Also what "your usual" will be built from."""
    query = (
        select(Order)
        .where(Order.user_id == user.id)
        .order_by(Order.placed_at.desc(), Order.id)
        .limit(limit)
        # Load everything order_out needs in a few queries, however many orders there are.
        .options(
            selectinload(Order.restaurant),
            selectinload(Order.items).selectinload(OrderItem.dish),
        )
    )
    return [order_out(order) for order in db.scalars(query)]


def latest_order(db: Session, user: User) -> Order:
    query = select(Order).where(Order.user_id == user.id).order_by(Order.placed_at.desc()).limit(1)
    order = db.scalar(query)
    if order is None:
        raise AppError(ErrorCode.ORDER_NOT_FOUND, "This user has not ordered anything yet.")
    return order


def track_order(db: Session, user: User, order_id: uuid.UUID | None = None) -> TrackResponse:
    order = find_order(db, user, order_id) if order_id else latest_order(db, user)
    now = clock.now()
    steps = [
        TimelineStep(status=step.status, at=step.at, reached=step.at <= now)
        for step in order_steps(order)
    ]
    return TrackResponse(**order_out(order).model_dump(), timeline=steps)


def cancel_order(db: Session, user: User, order_id: uuid.UUID) -> OrderResponse:
    lock_user(db, user)
    order = find_order(db, user, order_id)
    status = status_at(order_steps(order), clock.now())
    if status not in CANCELLABLE:
        raise AppError(
            ErrorCode.CANNOT_CANCEL,
            f"This order is {status}. Orders can only be cancelled before preparation starts. "
            "Tell the user it was not cancelled now.",
            {"order_id": str(order.id), "status": status},
        )
    order.cancelled_at = clock.now()
    db.commit()
    return order_out(order)
