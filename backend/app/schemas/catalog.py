"""Search and menu. Descriptions here are always the cleaned text, never the raw one."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, model_validator

from app.core.allergens import Allergen
from app.core.diet import VegType
from app.core.guardrails import ALLERGEN_NOTE
from app.schemas.common import Notice, SafeText, TightenOnly, Untagged

SearchText = Annotated[SafeText, Field(min_length=1, max_length=100)]
Spice = Annotated[int, Field(ge=0, le=5, description="0 = not spicy, 5 = hottest")]


class SearchFilters(TightenOnly):
    query: SearchText | None = Field(
        default=None, description="Words from a dish, cuisine or restaurant name"
    )
    cuisine: SearchText | None = None
    veg_only: bool = False
    max_price: int | None = Field(default=None, gt=0, description="Price of one dish, in rupees")
    min_rating: float | None = Field(default=None, ge=0, le=5, description="Restaurant rating")
    max_eta_minutes: int | None = Field(default=None, gt=0)
    min_spice: Spice | None = None
    max_spice: Spice | None = None
    sort: Literal["rating", "price", "eta"] = Field(
        default="rating", description="Best rated, cheapest or fastest first"
    )
    limit: int = Field(default=5, ge=1, le=20, description="Restaurants to return")

    @model_validator(mode="after")
    def spice_range_makes_sense(self) -> Self:
        if self.min_spice is not None and self.max_spice is not None:
            if self.min_spice > self.max_spice:
                raise ValueError("min_spice cannot be more than max_spice")
        return self


class MenuRequest(TightenOnly):
    """get_menu's optional input."""


class DishSummary(BaseModel):
    """The short form used in search results. The name includes the variant."""

    id: str
    name: str
    veg_type: VegType
    spice_level: int
    allergens: list[Allergen]  # declared and inferred together
    price: int
    rating: float
    eta_minutes: int


class DishOut(DishSummary):
    variant: str | None
    jain_friendly: bool
    restaurant_id: str
    restaurant_name: str


class MenuDish(DishOut):
    allowed: bool
    blocked_reasons: list[str]


class RestaurantSummary(BaseModel):
    id: str
    name: str
    cuisine: str
    rating: float
    distance_km: float
    open_hours: str
    open_now: bool  # takes orders now; the one field to read


class RestaurantOut(RestaurantSummary):
    city: str
    description: str
    price_band: int
    is_open: bool  # the dataset's own flag
    accepting_orders: bool  # the same as open_now, kept for older clients


class RestaurantMatch(RestaurantSummary):
    matching_dish_count: int
    dishes: list[DishSummary]  # the best few; the menu has the rest


class NoResultsReason(BaseModel):
    blocking_filters: list[str]  # removing any one of these gives results
    message: str
    blocked_by: list[str] = []  # why every match is unsafe: "peanut", "jain diet"


class SearchResponse(BaseModel):
    city: str
    total_restaurants: int
    restaurants: list[RestaurantMatch]
    hidden_unsafe_dishes: int  # matched everything except the user's diet or allergens
    no_results_reason: NoResultsReason | None
    allergen_note: str = ALLERGEN_NOTE
    warnings: list[Notice]
    untagged: Untagged | None = None


class MenuResponse(BaseModel):
    restaurant: RestaurantOut
    dishes: list[MenuDish]
    allergen_note: str = ALLERGEN_NOTE
    warnings: list[Notice]
    untagged: Untagged | None = None
