"""The door to /mcp: no valid token, no entry."""

import uuid

from anyio import to_thread
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.errors import AppError, ErrorCode
from app.db import SessionLocal
from app.services.users import get_user_by_token


def find_user_id(token: str) -> uuid.UUID | None:
    with SessionLocal() as db:
        user = get_user_by_token(db, token)
        return user.id if user else None


class RequireToken:
    """Wraps the MCP app. Tools read the user id that is stored here, and nothing else."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        request = Request(scope)
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        user_id = None
        if scheme.lower() == "bearer" and token:
            user_id = await to_thread.run_sync(
                find_user_id, token.strip()
            )  # it blocks: use a thread
        if user_id is None:
            error = AppError(
                ErrorCode.UNAUTHENTICATED,
                "Send a valid token as 'Authorization: Bearer <token>'. Get a test token from "
                "POST /api/eval/token.",
            )
            response = JSONResponse(
                error.body.model_dump(mode="json"), 401, {"WWW-Authenticate": "Bearer"}
            )
            await response(scope, receive, send)
            return
        request.state.user_id = user_id
        await self.app(scope, receive, send)
