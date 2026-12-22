import pytest

from app.core.diet import Diet, VegType, dish_allowed_for_diet

# Every combination: (veg_type, jain_friendly) -> diets that may eat it.
ALLOWED = {
    ("veg", True): {"veg", "jain", "eggetarian", "nonveg"},
    ("veg", False): {"veg", "eggetarian", "nonveg"},
    ("egg", True): {"eggetarian", "nonveg"},
    ("egg", False): {"eggetarian", "nonveg"},
    ("nonveg", True): {"nonveg"},  # contradictory data must not fool the Jain rule
    ("nonveg", False): {"nonveg"},
}


@pytest.mark.parametrize("diet", list(Diet))
@pytest.mark.parametrize(("veg_type", "jain_friendly"), ALLOWED)
def test_full_diet_matrix(diet, veg_type, jain_friendly):
    expected = diet in ALLOWED[(veg_type, jain_friendly)]
    assert dish_allowed_for_diet(diet, VegType(veg_type), jain_friendly) is expected


def test_unknown_diet_is_refused():
    assert dish_allowed_for_diet("keto", VegType.VEG, True) is False
