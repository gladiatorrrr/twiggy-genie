"""A small fixed-window rate limiter, used as a FastAPI dependency.

Counts live in this process's memory: they reset on restart and are not shared between
workers. That is enough for one instance; several instances would need Redis.
"""

import time
from collections import Counter
from threading import Lock

from fastapi import Request

from app.config import settings
from app.core.errors import AppError, ErrorCode

WINDOW_SECONDS = 60


class RateLimiter:
    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.window = 0
        self.counts: Counter[str] = Counter()
        self.lock = Lock()  # FastAPI runs sync dependencies in several threads

    def __call__(self, request: Request) -> None:
        ip = request.client.host if request.client else "unknown"
        now = time.time()
        with self.lock:
            window = int(now // WINDOW_SECONDS)
            if window != self.window:  # a new minute: forget everyone, so memory stays bounded
                self.window = window
                self.counts.clear()
            self.counts[ip] += 1
            exceeded = self.counts[ip] > self.limit
        if exceeded:
            retry_after = WINDOW_SECONDS - int(now % WINDOW_SECONDS)
            raise AppError(
                ErrorCode.RATE_LIMITED,
                f"Too many requests. Try again in {retry_after} seconds.",
                details={"retry_after_seconds": retry_after},
                headers={"Retry-After": str(retry_after)},
            )


# Applied only to /api/auth/*, /api/auth/guest and /api/eval/token.
auth_rate_limit = RateLimiter(settings.auth_rate_limit_per_minute)
eval_rate_limit = RateLimiter(settings.eval_rate_limit_per_minute)
guest_rate_limit = RateLimiter(settings.guest_rate_limit_per_minute)
