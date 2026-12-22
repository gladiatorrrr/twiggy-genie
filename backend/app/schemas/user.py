import uuid
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.core.allergens import Allergen
from app.core.diet import Diet
from app.schemas.common import (
    AllergenList,
    Budget,
    CityField,
    DietField,
    Latitude,
    Longitude,
    SafeText,
)

Name = Annotated[SafeText, Field(min_length=1, max_length=100)]
Address = Annotated[SafeText, Field(min_length=1, max_length=300)]


class LocationMixin(BaseModel):
    """lat and lng only make sense together."""

    address_line: Address | None = None
    lat: Latitude | None = None
    lng: Longitude | None = None

    @model_validator(mode="after")
    def coordinates_come_in_pairs(self) -> Self:
        if (self.lat is None) != (self.lng is None):
            raise ValueError("lat and lng must be sent together")
        return self


class SignupRequest(LocationMixin):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: Name
    diet: DietField
    city: CityField
    allergens: AllergenList = []
    default_budget: Budget | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class ProfileUpdate(LocationMixin):
    """Every field is optional; only the fields sent are changed."""

    name: Name | None = None
    diet: DietField | None = None
    city: CityField | None = None
    allergens: AllergenList | None = None
    default_budget: Budget | None = None

    @model_validator(mode="after")
    def null_only_clears_the_budget(self) -> Self:
        for field in self.model_fields_set - {"default_budget"}:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null; leave it out to keep it unchanged")
        return self


class EvalTokenRequest(BaseModel):
    diet: DietField
    city: CityField
    allergens: AllergenList = []
    budget: Budget = 500


class GuestRequest(EvalTokenRequest):
    """ "Try instantly" in the web app: the same profile fields as an eval token."""


class AccessToken(BaseModel):
    access_token: str
    token_type: str = "bearer"


class EvalToken(BaseModel):
    """The grader contract: exactly this one field."""

    token: str


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    name: str
    diet: Diet
    allergens: list[Allergen]
    other_allergens: list[str]
    default_budget: int | None
    city: str
    address_line: str
    lat: float
    lng: float
    is_eval_user: bool
    is_guest: bool
