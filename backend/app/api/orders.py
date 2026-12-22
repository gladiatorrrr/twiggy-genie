import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.schemas.order import OrderResponse, PlaceOrder, PreviewResponse, TrackResponse
from app.services import orders

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/preview")
def preview(user: CurrentUser, db: DbSession) -> PreviewResponse:
    return orders.preview_order(db, user)


@router.post("", status_code=201)
def place(data: PlaceOrder, user: CurrentUser, db: DbSession) -> OrderResponse:
    return orders.place_order(db, user, data)


@router.get("")
def list_all(
    user: CurrentUser, db: DbSession, limit: Annotated[int, Query(ge=1, le=50)] = 10
) -> list[OrderResponse]:
    return orders.list_orders(db, user, limit)


@router.get("/{order_id}")
def track(order_id: uuid.UUID, user: CurrentUser, db: DbSession) -> TrackResponse:
    return orders.track_order(db, user, order_id)


@router.post("/{order_id}/cancel")
def cancel(order_id: uuid.UUID, user: CurrentUser, db: DbSession) -> OrderResponse:
    return orders.cancel_order(db, user, order_id)
