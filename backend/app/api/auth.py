from datetime import timedelta

from fastapi import APIRouter, Depends

from app.api.deps import DbSession
from app.config import settings
from app.core.errors import AppError, ErrorCode
from app.core.rate_limit import auth_rate_limit, guest_rate_limit
from app.core.security import create_token
from app.models import User
from app.schemas.user import AccessToken, GuestRequest, LoginRequest, SignupRequest
from app.services.users import check_login, create_guest_user, create_user

router = APIRouter(prefix="/api/auth", tags=["auth"], dependencies=[Depends(auth_rate_limit)])


def token_for(user: User) -> AccessToken:
    lifetime = timedelta(hours=settings.access_token_hours)
    return AccessToken(access_token=create_token(user.id, lifetime))


@router.post("/signup", status_code=201)
def signup(data: SignupRequest, db: DbSession) -> AccessToken:
    return token_for(create_user(db, data))


@router.post("/login")
def login(data: LoginRequest, db: DbSession) -> AccessToken:
    user = check_login(db, data.email, data.password)
    if user is None:
        # Same message for an unknown email and a wrong password.
        raise AppError(ErrorCode.INVALID_CREDENTIALS, "Incorrect email or password. Try again.")
    return token_for(user)


@router.post("/guest", status_code=201, dependencies=[Depends(guest_rate_limit)])
def guest(data: GuestRequest, db: DbSession) -> AccessToken:
    """ "Try instantly": a new account with this profile and no password."""
    return token_for(create_guest_user(db, data))
