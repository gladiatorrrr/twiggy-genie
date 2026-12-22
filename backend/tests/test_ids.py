"""core/ids.py: ids as people and models type them."""

import pytest

from app.core.ids import dish_id, restaurant_id


@pytest.mark.parametrize(
    "typed, strict",
    [("R0049", "R049"), ("r49", "R049"), ("R49", "R049"), (" R049 ", "R049"), ("r 7", "R007"),
     ("R120", "R120"), ("R1234", "R1234")],
)  # fmt: skip
def test_restaurant_ids(typed, strict):
    assert restaurant_id(typed) == strict


@pytest.mark.parametrize(
    "typed, strict",
    [("d1216", "D1216"), ("D01216", "D1216"), ("D1", "D0001"), ("d0001", "D0001"),
     ("D3000", "D3000")],
)  # fmt: skip
def test_dish_ids(typed, strict):
    assert dish_id(typed) == strict


@pytest.mark.parametrize("typed", ["Dosa", "R4x9", "49", "", "D-12"])
def test_anything_else_is_only_trimmed_and_uppercased(typed):
    assert restaurant_id(typed) == typed.strip().upper()


def test_the_letter_must_match_the_kind():
    assert restaurant_id("D49") == "D49"  # a dish id is not a restaurant
    assert dish_id("R49") == "R49"
