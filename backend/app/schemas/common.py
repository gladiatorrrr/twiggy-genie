"""Validated field types shared by several request schemas."""

from typing import TYPE_CHECKING, Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, Field

from app.core.cities import normalise_city
from app.core.diet import Diet

if TYPE_CHECKING:
    from app.core.guardrails import Extra


def reject_unstorable_characters(value: str) -> str:
    """Postgres cannot store NUL or half of a surrogate pair (a broken emoji)."""
    for char in value:
        if ord(char) < 32 or ord(char) == 127:
            raise ValueError("must not contain control characters")
        if 0xD800 <= ord(char) <= 0xDFFF:
            raise ValueError("must be valid unicode")
    return value


def lowercase(value: object) -> object:
    return value.strip().lower() if isinstance(value, str) else value


SafeText = Annotated[str, AfterValidator(reject_unstorable_characters)]
DietField = Annotated[Diet, BeforeValidator(lowercase)]
CityField = Annotated[str, AfterValidator(normalise_city)]

# Unknown allergens are accepted here and sorted out by core.allergens.parse_allergens().
AllergenList = Annotated[list[Annotated[SafeText, Field(max_length=100)]], Field(max_length=50)]

# strict: "500", 500.5 and true are wrong types, not numbers to convert.
Budget = Annotated[int, Field(strict=True, gt=0, le=1_000_000, description="Rupees")]
Latitude = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
Longitude = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]

# Loose on purpose: an unknown id should give a helpful "not found", not a format error.
IdText = Annotated[SafeText, Field(min_length=1, max_length=100)]


class Notice(BaseModel):
    """Something the agent must tell the user, but which does not block the request."""

    code: str
    message: str


class Untagged(BaseModel):
    """Allergies that restaurants do not tag, and the dishes hidden because of their names."""

    allergies: list[str]  # as the user typed them, cleaned
    hidden_dishes: list[str]


EXTRA_ALLERGENS_HELP = (
    "Allergies the user stated in this conversation that may not be in their profile, e.g. "
    '["milk"]. Only adds checks: the profile\'s allergies always apply too.'
)
EXTRA_DIET_HELP = (
    "A diet the user stated in this conversation. Only tightens: the stricter of this and the "
    "profile's diet applies, so it can never allow more."
)


class TightenOnly(BaseModel):
    """Optional rules from outside the profile (a chat). They can only make checks stricter."""

    extra_allergens: AllergenList | None = Field(default=None, description=EXTRA_ALLERGENS_HELP)
    extra_diet: DietField | None = Field(default=None, description=EXTRA_DIET_HELP)

    def extra(self) -> "Extra | None":
        from app.core.guardrails import Extra  # guardrails imports the models; keep this light

        return Extra.parse(self.extra_allergens, self.extra_diet)
