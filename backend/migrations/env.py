"""Alembic environment: uses the application's own engine and models, so there is a single source of truth."""
from alembic import context

from app import db, models  # noqa: F401  (models registers the tables on Base.metadata)
from app.config import settings

target_metadata = db.Base.metadata


def run_migrations_offline() -> None:
    context.configure(url=settings.database_url, target_metadata=target_metadata, literal_binds=True, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    with db.engine.connect() as connection:  # looked up lazily so callers/tests can swap the engine
        # render_as_batch: SQLite cannot ALTER most things in place
        context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
