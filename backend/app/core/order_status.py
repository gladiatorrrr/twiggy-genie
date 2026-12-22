"""The order simulator. Status is computed from the clock, so no background job can fail."""

from datetime import datetime, timedelta
from enum import StrEnum
from typing import NamedTuple


class OrderStatus(StrEnum):
    PLACED = "PLACED"
    ACCEPTED = "ACCEPTED"
    PREPARING = "PREPARING"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


ACCEPTED_AFTER_MINUTES = 1
PREPARING_AFTER_MINUTES = 2  # every dish takes at least 10 minutes, so this comes before pickup

CANCELLABLE = {OrderStatus.PLACED, OrderStatus.ACCEPTED}


class Step(NamedTuple):
    status: OrderStatus
    at: datetime


def timeline(
    placed_at: datetime,
    cancelled_at: datetime | None,
    prep_minutes: int,
    eta_minutes: int,
    speed: float,
) -> list[Step]:
    """When the order reaches each status. speed=10 fits ten minutes into each real one."""
    minutes = {
        OrderStatus.PLACED: 0,
        OrderStatus.ACCEPTED: ACCEPTED_AFTER_MINUTES,
        OrderStatus.PREPARING: PREPARING_AFTER_MINUTES,
        OrderStatus.OUT_FOR_DELIVERY: prep_minutes,
        OrderStatus.DELIVERED: eta_minutes,
    }
    steps = [Step(s, placed_at + timedelta(minutes=m / speed)) for s, m in minutes.items()]
    if cancelled_at is None:
        return steps
    # Keep only what happened before the cancellation.
    return [s for s in steps if s.at <= cancelled_at] + [Step(OrderStatus.CANCELLED, cancelled_at)]


def status_at(steps: list[Step], now: datetime) -> OrderStatus:
    """The last step already reached. The first step is always reached."""
    return [step.status for step in steps if step.at <= now or step is steps[0]][-1]
