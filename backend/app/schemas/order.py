import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.core.order_status import OrderStatus
from app.schemas.cart import CartResponse
from app.schemas.common import IdText, TightenOnly


class Acknowledgement(StrEnum):
    """Named after the PlaceOrder fields that satisfy them."""

    HIGH_VALUE = "acknowledge_high_value"
    OVER_BUDGET = "acknowledge_over_budget"


class PreviewRequest(TightenOnly):
    """preview_order's optional input. The rules sent here are checked again by place_order."""


class PreviewResponse(BaseModel):
    confirmation_id: str
    expires_at: datetime
    cart: CartResponse
    delivery_address: str
    required_acknowledgements: list[Acknowledgement]
    next_step: str


class PlaceOrder(BaseModel):
    confirmation_id: IdText
    acknowledge_high_value: bool = Field(
        default=False, description="Only after the user agrees again to a large total"
    )
    acknowledge_over_budget: bool = Field(
        default=False, description="Only after the user agrees to go over their budget"
    )


class OrderLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int


class OrderResponse(BaseModel):
    id: uuid.UUID
    status: OrderStatus
    restaurant_id: str
    restaurant_name: str
    items: list[OrderLine]
    total: int
    delivery_address: str
    eta_minutes: int
    placed_at: datetime
    estimated_delivery_at: datetime | None  # None once cancelled
    can_cancel: bool


class TimelineStep(BaseModel):
    status: OrderStatus
    at: datetime  # an estimate until it is reached
    reached: bool


class TrackResponse(OrderResponse):
    timeline: list[TimelineStep]
