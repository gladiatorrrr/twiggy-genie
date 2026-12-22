"""Database engine, session and the base class for all models."""

from collections.abc import Iterator
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.config import settings


def pool_options(pool_size: int, max_overflow: int) -> dict[str, Any]:
    """A small pool per process. 0 means none: every session opens and closes a connection."""
    if pool_size == 0:
        return {"poolclass": NullPool}
    return {
        "pool_size": pool_size,
        "max_overflow": max_overflow,
        "pool_pre_ping": True,  # replace connections the server closed (Neon suspends when idle)
        "pool_recycle": 300,
    }


engine = create_engine(
    settings.database_url,
    **pool_options(settings.db_pool_size, settings.db_max_overflow),
    # A pooler such as Neon's can use a different server connection for each transaction, and a
    # statement prepared on one may be missing on the next. None turns prepared statements off,
    # which is safe with any pooler.
    connect_args={"prepare_threshold": None, "connect_timeout": 10},
)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request, always closed."""
    with SessionLocal() as session:
        yield session
