from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.models import User
from app.schemas.user import ProfileUpdate, UserResponse
from app.services.users import update_profile

router = APIRouter(prefix="/api/me", tags=["profile"])


@router.get("", response_model=UserResponse)
def read_me(user: CurrentUser) -> User:
    return user


@router.patch("", response_model=UserResponse)
def patch_me(data: ProfileUpdate, user: CurrentUser, db: DbSession) -> User:
    return update_profile(db, user, data)
