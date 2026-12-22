"""Alembic entry point. Uses the app's models, and a direct connection if one is configured."""

from alembic import context
from sqlalchemy import create_engine

import app.models  # noqa: F401  (registers all tables)
from app.config import settings
from app.db import Base

engine = create_engine(settings.direct_database_url or settings.database_url)

with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
