from datetime import timedelta

from fastapi import APIRouter, Depends

from app.api.deps import DbSession
from app.config import settings
from app.core.rate_limit import eval_rate_limit
from app.core.security import create_token
from app.schemas.user import EvalToken, EvalTokenRequest
from app.services.users import create_eval_user

router = APIRouter(prefix="/api/eval", tags=["eval"])


@router.post("/token", dependencies=[Depends(eval_rate_limit)])
def eval_token(data: EvalTokenRequest, db: DbSession) -> EvalToken:
    """Grader contract: creates a fresh user with this profile. Needs no other auth."""
    user = create_eval_user(db, data)
    return EvalToken(token=create_token(user.id, timedelta(hours=settings.eval_token_hours)))
