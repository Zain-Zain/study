from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import text

from app.db import Base, make_engine, run_migrations


def test_models_match_migrations(tmp_path):
    url = f"sqlite:///{tmp_path}/m.db"
    run_migrations(url)
    engine = make_engine(url)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    engine.dispose()
    assert diff == []


def test_foreign_keys_enforced_and_cascade(tmp_path):
    url = f"sqlite:///{tmp_path}/m.db"
    run_migrations(url)
    engine = make_engine(url)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (id, monthly_budget_usd) VALUES (1, 1.0)"))
        conn.execute(
            text("INSERT INTO subjects (user_id, name, name_key) VALUES (1, 'A', 'a')")
        )
        conn.execute(text("DELETE FROM users WHERE id = 1"))
        assert conn.execute(text("SELECT COUNT(*) FROM subjects")).scalar_one() == 0
    engine.dispose()
