"""Diet rules. This is the single place that decides if a dish suits a diet."""

from enum import StrEnum


class Diet(StrEnum):
    VEG = "veg"
    JAIN = "jain"
    EGGETARIAN = "eggetarian"
    NONVEG = "nonveg"


class VegType(StrEnum):
    VEG = "veg"
    EGG = "egg"
    NONVEG = "nonveg"


def dish_allowed_for_diet(diet: Diet, veg_type: VegType, jain_friendly: bool) -> bool:
    if diet == Diet.NONVEG:
        return True
    if diet == Diet.EGGETARIAN:
        return veg_type in (VegType.VEG, VegType.EGG)
    if diet == Diet.VEG:
        return veg_type == VegType.VEG
    if diet == Diet.JAIN:
        return veg_type == VegType.VEG and jain_friendly
    return False  # unknown diet: refuse rather than guess
