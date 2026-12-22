from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.schemas.cart import CartChange, CartResponse
from app.services import cart

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("")
def view(user: CurrentUser, db: DbSession) -> CartResponse:
    return cart.view_cart(db, user)


@router.post("/items")
def change(data: CartChange, user: CurrentUser, db: DbSession) -> CartResponse:
    return cart.change_cart(db, user, data)


@router.delete("")
def clear(user: CurrentUser, db: DbSession) -> CartResponse:
    return cart.clear_cart(db, user)
