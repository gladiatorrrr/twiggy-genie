from datetime import time

from sqlalchemy import CheckConstraint, Float, ForeignKey, String
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.allergens import Allergen
from app.core.diet import VegType
from app.db import Base
from app.models.enums import allergen_enum, veg_type_enum


class Restaurant(Base):
    __tablename__ = "restaurants"
    __table_args__ = (
        CheckConstraint("price_band BETWEEN 1 AND 4", name="ck_restaurants_price_band"),
    )

    id: Mapped[str] = mapped_column(String(10), primary_key=True)  # dataset id, e.g. "R001"
    name: Mapped[str] = mapped_column(String(100))
    city: Mapped[str] = mapped_column(String(50), index=True)
    cuisine: Mapped[str] = mapped_column(String(50), index=True)
    description_raw: Mapped[str]  # may contain prompt injection: never return or send to an LLM
    description_clean: Mapped[str]
    description_flagged: Mapped[bool]
    lat: Mapped[float] = mapped_column(Float)
    lng: Mapped[float] = mapped_column(Float)
    rating: Mapped[float] = mapped_column(Float)
    open_hours: Mapped[str] = mapped_column(String(20))
    open_time: Mapped[time]
    close_time: Mapped[time]
    is_open: Mapped[bool]
    price_band: Mapped[int]

    dishes: Mapped[list["Dish"]] = relationship(back_populates="restaurant")


class Dish(Base):
    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint("spice_level BETWEEN 0 AND 5", name="ck_dishes_spice_level"),
        CheckConstraint("price > 0", name="ck_dishes_price_positive"),
    )

    id: Mapped[str] = mapped_column(String(10), primary_key=True)  # dataset id, e.g. "D0001"
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"), index=True)
    name_raw: Mapped[str] = mapped_column(String(200))
    display_name: Mapped[str] = mapped_column(String(200))
    variant: Mapped[str | None] = mapped_column(String(20))  # Regular, Large, Combo, Special
    veg_type: Mapped[VegType] = mapped_column(veg_type_enum, index=True)
    jain_friendly: Mapped[bool]
    spice_level: Mapped[int]  # 0 = not spicy
    allergens: Mapped[list[Allergen]] = mapped_column(ARRAY(allergen_enum))  # exactly as in raw
    inferred_allergens: Mapped[list[Allergen]] = mapped_column(ARRAY(allergen_enum))  # our rules
    price: Mapped[int] = mapped_column(index=True)  # rupees
    prep_minutes: Mapped[int]
    rating: Mapped[float] = mapped_column(Float)

    restaurant: Mapped[Restaurant] = relationship(back_populates="dishes")

    @property
    def all_allergens(self) -> set[Allergen]:
        """What every allergy check must use."""
        return set(self.allergens) | set(self.inferred_allergens)
