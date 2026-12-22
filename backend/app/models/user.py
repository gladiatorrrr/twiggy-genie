import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Float, String, func
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.core.allergens import Allergen
from app.core.diet import Diet
from app.db import Base
from app.models.enums import allergen_enum, diet_enum


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email = lower(email)", name="ck_users_email_lowercase"),
        CheckConstraint("default_budget > 0", name="ck_users_budget_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str | None]  # NULL for eval users, who cannot log in with a password
    name: Mapped[str] = mapped_column(String(100))
    diet: Mapped[Diet] = mapped_column(diet_enum)
    allergens: Mapped[list[Allergen]] = mapped_column(ARRAY(allergen_enum))
    # Text we did not recognise. It cannot be checked against dishes, so the agent must warn.
    other_allergens: Mapped[list[str]] = mapped_column(ARRAY(String(100)))
    default_budget: Mapped[int | None]  # rupees
    city: Mapped[str] = mapped_column(String(50))
    address_line: Mapped[str] = mapped_column(String(300))
    lat: Mapped[float] = mapped_column(Float)
    lng: Mapped[float] = mapped_column(Float)
    is_eval_user: Mapped[bool] = mapped_column(default=False)
    # Made by "Try instantly" in the web app: no password, one browser's own account.
    is_guest: Mapped[bool] = mapped_column(default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
