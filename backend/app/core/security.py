"""Password hashing and JWT handling. No database access here."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.config import settings

ALGORITHM = "HS256"
hasher = PasswordHasher()

# Checked when the email is unknown, so a login attempt takes the same time either way and
# response time does not reveal which emails are registered.
DUMMY_HASH = hasher.hash("no-such-user")


def hash_password(password: str) -> str:
    return hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        hasher.verify(password_hash or DUMMY_HASH, password)
    except VerifyMismatchError:
        return False
    return password_hash is not None


def create_token(user_id: uuid.UUID, lifetime: timedelta) -> str:
    now = datetime.now(UTC)
    claims = {"sub": str(user_id), "iat": now, "exp": now + lifetime, "jti": uuid.uuid4().hex}
    return jwt.encode(claims, settings.jwt_secret, algorithm=ALGORITHM)


def read_token(token: str) -> uuid.UUID | None:
    """The user id in a valid token, or None if it is invalid, expired or incomplete."""
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[ALGORITHM],  # fixed list: the token must not choose its own algorithm
            options={"require": ["sub", "iat", "exp", "jti"]},
        )
        return uuid.UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        return None
