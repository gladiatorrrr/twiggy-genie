"""FastAPI application. Run from backend/:  uv run uvicorn app.main:app --reload"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.routing import Route

from app.api import auth, cart, eval, genie, health, me, orders, restaurants
from app.config import settings
from app.core.errors import AppError, ErrorBody, ErrorCode, validation_error
from app.mcp import tools  # noqa: F401  (registers the MCP tools)
from app.mcp.server import create_mcp_app, mcp

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

mcp_app = create_mcp_app()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Starts the MCP request handler. Without this, the first call to /mcp fails."""
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="Twiggy Commerce API",
    lifespan=lifespan,
    responses={"4XX": {"model": ErrorBody}, "5XX": {"model": ErrorBody}},
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Every failure leaves the API as {"code", "message", "details"} ---


@app.exception_handler(AppError)
def app_error(_: Request, error: AppError) -> JSONResponse:
    return JSONResponse(error.body.model_dump(mode="json"), error.http_status, error.headers)


@app.exception_handler(RequestValidationError)
def invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
    return app_error(request, validation_error(error.errors()))


@app.exception_handler(HTTPException)
def framework_error(request: Request, error: HTTPException) -> JSONResponse:
    """Errors FastAPI raises itself. Our own code only raises AppError."""
    code = {404: ErrorCode.ROUTE_NOT_FOUND, 405: ErrorCode.METHOD_NOT_ALLOWED}.get(
        error.status_code, ErrorCode.BAD_REQUEST
    )
    message = f"{error.detail}. See /docs for the available requests."
    return app_error(request, AppError(code, message, headers=error.headers))


@app.exception_handler(Exception)
def unexpected_error(request: Request, _: Exception) -> JSONResponse:
    """A bug. The server log has the traceback; the client must not see it."""
    message = "Something went wrong on our side. Check the cart or orders before trying again."
    return app_error(request, AppError(ErrorCode.INTERNAL_ERROR, message))


for module in (health, auth, me, eval, restaurants, cart, orders, genie):
    app.include_router(module.router)

app.router.routes.append(Route("/mcp", endpoint=mcp_app))
