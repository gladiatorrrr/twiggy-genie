"""Dependencies shared by the API routes."""

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.errors import AppError, ErrorCode
from app.db import get_db
from app.models import User
from app.services.users import get_user_by_token

DbSession = Annotated[Session, Depends(get_db)]
bearer = HTTPBearer(auto_error=False)


def get_current_user(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    """The only way a route learns who is calling. Never take a user id from the request."""
    user = get_user_by_token(db, credentials.credentials) if credentials else None
    if user is None:
        raise AppError(
            ErrorCode.UNAUTHENTICATED,
            "The token is missing, invalid or expired. Log in, or get a new test token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
