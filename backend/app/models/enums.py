"""Postgres enum types built from the Python enums in app/core."""

from enum import StrEnum

from sqlalchemy import Enum

from app.core.allergens import Allergen
from app.core.diet import Diet, VegType


def pg_enum(enum_class: type[StrEnum], name: str) -> Enum:
    # Store the values ("tree_nut"), not the Python member names ("TREE_NUT").
    return Enum(enum_class, name=name, values_callable=lambda e: [member.value for member in e])


diet_enum = pg_enum(Diet, "diet")
veg_type_enum = pg_enum(VegType, "veg_type")
allergen_enum = pg_enum(Allergen, "allergen")
