"""Importing this package registers every table on Base.metadata (Alembic relies on that)."""

from app.models.cart import Cart, CartItem
from app.models.genie import GenieConversation, GenieMessage
from app.models.order import Order, OrderConfirmation, OrderItem
from app.models.restaurant import Dish, Restaurant
from app.models.user import User

__all__ = [
    "Cart",
    "CartItem",
    "Dish",
    "GenieConversation",
    "GenieMessage",
    "Order",
    "OrderConfirmation",
    "OrderItem",
    "Restaurant",
    "User",
]
