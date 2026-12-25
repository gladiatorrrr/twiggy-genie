from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

from app.config import settings
from app.core.guardrails import ALLERGEN_NOTE
from app.schemas.catalog import DishOut, RestaurantOut
from app.schemas.common import IdText, Notice, TightenOnly, Untagged


class CartChange(TightenOnly):
    dish_id: IdText
    quantity: int = Field(default=1, ge=0, le=settings.max_quantity_per_dish)
    mode: Literal["add", "set"] = Field(
        default="add",
        description="add: on top of what is there. set: exactly this many; 0 removes the dish",
    )
    replace_cart: bool = Field(
        default=False, description="Empty a cart from another restaurant first. Ask the user."
    )

    @model_validator(mode="after")
    def adding_needs_at_least_one(self) -> Self:
        if self.mode == "add" and self.quantity == 0:
            raise ValueError('quantity 0 only works with mode "set"')
        return self


class CartLine(BaseModel):
    dish: DishOut
    quantity: int
    line_total: int


class CartResponse(BaseModel):
    restaurant: RestaurantOut | None  # None when the cart is empty
    items: list[CartLine]
    total: int
    eta_minutes: int | None
    default_budget: int | None
    over_budget: bool  # above the user's default budget
    high_value: bool  # above HIGH_VALUE_LIMIT
    allergen_note: str = ALLERGEN_NOTE
    warnings: list[Notice]
    untagged: Untagged | None = None
