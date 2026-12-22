from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.schemas.catalog import MenuRequest, MenuResponse, SearchFilters, SearchResponse
from app.schemas.common import IdText
from app.services import catalog

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


@router.get("")
def search(
    filters: Annotated[SearchFilters, Query()], user: CurrentUser, db: DbSession
) -> SearchResponse:
    return catalog.search_restaurants(db, user, filters)


@router.get("/{restaurant_id}/menu")
def menu(
    restaurant_id: IdText,
    options: Annotated[MenuRequest, Query()],
    user: CurrentUser,
    db: DbSession,
) -> MenuResponse:
    return catalog.get_menu(db, user, restaurant_id, options.extra())
