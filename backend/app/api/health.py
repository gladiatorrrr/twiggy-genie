from fastapi import APIRouter
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import DbSession
from app.core.errors import AppError, ErrorCode

router = APIRouter(tags=["health"])


@router.get("/health")
def health(db: DbSession) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise AppError(
            ErrorCode.SERVICE_UNAVAILABLE, "The database is unavailable. Try again soon."
        ) from None
    return {"status": "ok"}
