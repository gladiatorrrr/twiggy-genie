"""Creating, authenticating and updating users."""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.allergens import parse_allergens
from app.core.cities import CITY_CENTRES, default_address
from app.core.errors import AppError, ErrorCode
from app.core.security import hash_password, read_token, verify_password
from app.models import User
from app.schemas.user import EvalTokenRequest, GuestRequest, ProfileUpdate, SignupRequest


def create_user(db: Session, data: SignupRequest) -> User:
    known, other = parse_allergens(data.allergens)
    lat, lng = CITY_CENTRES[data.city]
    if data.lat is not None and data.lng is not None:
        lat, lng = data.lat, data.lng
    user = User(
        email=data.email.lower(),
        password_hash=hash_password(data.password),
        name=data.name,
        diet=data.diet,
        allergens=known,
        other_allergens=other,
        default_budget=data.default_budget,
        city=data.city,
        address_line=data.address_line or default_address(data.city),
        lat=lat,
        lng=lng,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as error:
        # Relying on the unique constraint also covers two signups at the same moment.
        db.rollback()
        message = "This email is already registered. Log in instead."
        raise AppError(ErrorCode.EMAIL_TAKEN, message) from error
    return user


def create_eval_user(db: Session, data: EvalTokenRequest) -> User:
    known, other = parse_allergens(data.allergens)
    lat, lng = CITY_CENTRES[data.city]
    user = User(
        email=f"eval-{uuid.uuid4().hex}@example.com",
        password_hash=None,
        name="Eval user",
        diet=data.diet,
        allergens=known,
        other_allergens=other,
        default_budget=data.budget,
        city=data.city,
        address_line=default_address(data.city),
        lat=lat,
        lng=lng,
        is_eval_user=True,
    )
    db.add(user)
    db.commit()
    return user


def create_guest_user(db: Session, data: GuestRequest) -> User:
    """A fresh account per visitor, so people trying the web app never share a cart."""
    known, other = parse_allergens(data.allergens)
    lat, lng = CITY_CENTRES[data.city]
    user = User(
        email=f"guest-{uuid.uuid4().hex}@example.com",
        password_hash=None,
        name="Guest",
        diet=data.diet,
        allergens=known,
        other_allergens=other,
        default_budget=data.budget,
        city=data.city,
        address_line=default_address(data.city),
        lat=lat,
        lng=lng,
        is_guest=True,
    )
    db.add(user)
    db.commit()
    return user


def check_login(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.email == email.lower()))
    password_ok = verify_password(password, user.password_hash if user else None)
    return user if password_ok else None


def get_user_by_token(db: Session, token: str) -> User | None:
    """Shared by the REST API now and the MCP server later."""
    user_id = read_token(token)
    return db.get(User, user_id) if user_id else None


def update_profile(db: Session, user: User, data: ProfileUpdate) -> User:
    changes = data.model_dump(exclude_unset=True)
    if "allergens" in changes:
        # The new list replaces both columns.
        user.allergens, user.other_allergens = parse_allergens(changes.pop("allergens"))
    if changes.get("city", user.city) != user.city:
        # The old address is in the old city. Use the new city's default unless one was sent.
        user.lat, user.lng = CITY_CENTRES[changes["city"]]
        user.address_line = default_address(changes["city"])
    for field, value in changes.items():
        setattr(user, field, value)
    db.commit()
    return user
