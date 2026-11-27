from alembic import context

import app.models  # noqa: F401  (register tables on Base.metadata)
from app.core.config import get_settings
from app.db import Base, make_engine

config = context.config
target_metadata = Base.metadata


def include_object(obj, name, type_, reflected, compare_to):
    # chunks_fts is a raw FTS5 virtual table (plus its shadow tables); autogenerate must ignore it.
    return not (type_ == "table" and name.startswith("chunks_fts"))


def _database_url() -> str:
    # run_migrations() sets the URL; the alembic CLI falls back to Settings.
    return config.get_main_option("sqlalchemy.url") or get_settings().database_url


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        include_object=include_object,
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = make_engine(_database_url())
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include_object,
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
