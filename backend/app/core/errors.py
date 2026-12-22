"""One error type and one shape for every failure: {"code", "message", "details"}."""

from collections.abc import Sequence
from enum import StrEnum
from typing import Any

from pydantic import BaseModel


class ErrorCode(StrEnum):
    """Stable: clients and tests rely on these. Never rename one. The README lists them all."""

    # Request and account
    VALIDATION_ERROR = "VALIDATION_ERROR"
    BAD_REQUEST = "BAD_REQUEST"
    UNAUTHENTICATED = "UNAUTHENTICATED"
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    EMAIL_TAKEN = "EMAIL_TAKEN"
    RATE_LIMITED = "RATE_LIMITED"
    ROUTE_NOT_FOUND = "ROUTE_NOT_FOUND"
    METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    # Catalogue and cart
    RESTAURANT_NOT_FOUND = "RESTAURANT_NOT_FOUND"
    DISH_NOT_FOUND = "DISH_NOT_FOUND"
    ALLERGEN_BLOCKED = "ALLERGEN_BLOCKED"
    DIET_BLOCKED = "DIET_BLOCKED"
    RESTAURANT_CLOSED = "RESTAURANT_CLOSED"
    OUT_OF_CITY = "OUT_OF_CITY"
    DIFFERENT_RESTAURANT = "DIFFERENT_RESTAURANT"
    QUANTITY_LIMIT = "QUANTITY_LIMIT"
    CART_EMPTY = "CART_EMPTY"
    # Orders
    CONFIRMATION_INVALID = "CONFIRMATION_INVALID"
    CONFIRMATION_EXPIRED = "CONFIRMATION_EXPIRED"
    CONFIRMATION_USED = "CONFIRMATION_USED"
    CART_CHANGED = "CART_CHANGED"
    HIGH_VALUE_ACK_REQUIRED = "HIGH_VALUE_ACK_REQUIRED"
    OVER_BUDGET_ACK_REQUIRED = "OVER_BUDGET_ACK_REQUIRED"
    ORDER_NOT_FOUND = "ORDER_NOT_FOUND"
    CANNOT_CANCEL = "CANNOT_CANCEL"
    # Genie
    CONVERSATION_NOT_FOUND = "CONVERSATION_NOT_FOUND"
    TURN_IN_PROGRESS = "TURN_IN_PROGRESS"
    GENIE_UNAVAILABLE = "GENIE_UNAVAILABLE"
    GENIE_BUSY = "GENIE_BUSY"
    GENIE_QUOTA_EXHAUSTED = "GENIE_QUOTA_EXHAUSTED"


# Every code that is not listed here breaks a business rule: 409 Conflict.
HTTP_STATUS = {
    ErrorCode.BAD_REQUEST: 400,
    ErrorCode.UNAUTHENTICATED: 401,
    ErrorCode.INVALID_CREDENTIALS: 401,
    ErrorCode.ROUTE_NOT_FOUND: 404,
    ErrorCode.RESTAURANT_NOT_FOUND: 404,
    ErrorCode.DISH_NOT_FOUND: 404,
    ErrorCode.ORDER_NOT_FOUND: 404,
    ErrorCode.CONVERSATION_NOT_FOUND: 404,
    ErrorCode.METHOD_NOT_ALLOWED: 405,
    ErrorCode.VALIDATION_ERROR: 422,
    ErrorCode.RATE_LIMITED: 429,
    ErrorCode.INTERNAL_ERROR: 500,
    ErrorCode.SERVICE_UNAVAILABLE: 503,
    ErrorCode.GENIE_UNAVAILABLE: 503,
    ErrorCode.GENIE_BUSY: 503,
    ErrorCode.GENIE_QUOTA_EXHAUSTED: 503,
}


class ErrorBody(BaseModel):
    code: ErrorCode
    message: str  # what went wrong, then what to do next
    details: dict[str, Any] = {}


class AppError(Exception):
    def __init__(
        self,
        code: ErrorCode,
        message: str,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.body = ErrorBody(code=code, message=message, details=details or {})
        self.headers = headers

    @property
    def http_status(self) -> int:
        return HTTP_STATUS.get(self.body.code, 409)


def validation_error(problems: Sequence[Any]) -> AppError:
    """From Pydantic's error list. Names the fields, never the values: one could be a password."""
    fields = [
        {"field": ".".join(str(part) for part in problem["loc"]), "problem": problem["msg"]}
        for problem in problems
    ]
    message = "The request is not valid. Fix the fields in details and try again."
    return AppError(ErrorCode.VALIDATION_ERROR, message, {"fields": fields})
