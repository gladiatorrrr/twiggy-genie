import secrets
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Index, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.restaurant import Dish, Restaurant


class OrderConfirmation(Base):
    """A one-time permission to order one exact cart. See services/orders.py."""

    __tablename__ = "order_confirmations"
    __table_args__ = (CheckConstraint("total > 0", name="ck_order_confirmations_total_positive"),)

    id: Mapped[str] = mapped_column(
        String(64), primary_key=True, default=lambda: secrets.token_urlsafe(32)
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    cart_hash: Mapped[str] = mapped_column(String(64))
    # Rules sent with the preview (a chat's allergies or diet), checked again when ordering.
    extra_rules: Mapped[dict | None] = mapped_column(JSONB)
    total: Mapped[int]  # rupees
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    requires_high_value_ack: Mapped[bool]
    requires_budget_ack: Mapped[bool]


class Order(Base):
    """Status is not stored: it is computed from placed_at and cancelled_at."""

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("total > 0", name="ck_orders_total_positive"),
        Index("ix_orders_user_id_placed_at", "user_id", "placed_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    # Unique, so one confirmation can never create two orders, even with concurrent requests.
    confirmation_id: Mapped[str] = mapped_column(ForeignKey("order_confirmations.id"), unique=True)
    total: Mapped[int]  # rupees
    # Copied from the user, so later profile changes do not rewrite past orders.
    delivery_address: Mapped[str] = mapped_column(String(300))
    delivery_lat: Mapped[float] = mapped_column(Float)
    delivery_lng: Mapped[float] = mapped_column(Float)
    prep_minutes: Mapped[int]
    eta_minutes: Mapped[int]
    placed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Fixed when the order is placed, so changing the setting never moves an order's timeline.
    simulator_speed: Mapped[float] = mapped_column(Float, default=1, server_default="1")

    restaurant: Mapped[Restaurant] = relationship()
    items: Mapped[list["OrderItem"]] = relationship(order_by="OrderItem.dish_id")


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_order_items_quantity_positive"),)

    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), primary_key=True
    )
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    quantity: Mapped[int]
    unit_price: Mapped[int]  # rupees, at the time of ordering

    dish: Mapped[Dish] = relationship()
