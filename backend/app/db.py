"""Database engine, session and the base class for all models."""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,  # replace connections the server has closed (Neon suspends when idle)
    pool_recycle=300,
    pool_size=5,
    max_overflow=10,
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
