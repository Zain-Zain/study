import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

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


def _seed_lecture_tree(conn):
    conn.execute(text("INSERT INTO users (id, monthly_budget_usd) VALUES (1, 1.0)"))
    conn.execute(
        text("INSERT INTO subjects (id, user_id, name, name_key) VALUES (1, 1, 'A', 'a')")
    )
    conn.execute(
        text(
            "INSERT INTO lectures (id, user_id, subject_id, title, original_filename, sha256,"
            " storage_key, size_bytes, page_count, status)"
            " VALUES (1, 1, 1, 'L', 'l.pdf', 'abc', 'k', 10, 1, 'ready')"
        )
    )
    conn.execute(
        text(
            "INSERT INTO slides (user_id, lecture_id, number, text, char_count, image_coverage)"
            " VALUES (1, 1, 1, 't', 1, 0.0)"
        )
    )
    conn.execute(
        text("INSERT INTO jobs (user_id, type, status, lecture_id) VALUES (1, 'x', 'queued', 1)")
    )


def test_deleting_subject_cascades_to_lectures_slides_jobs(tmp_path):
    url = f"sqlite:///{tmp_path}/m.db"
    run_migrations(url)
    engine = make_engine(url)
    with engine.begin() as conn:
        _seed_lecture_tree(conn)
        conn.execute(text("DELETE FROM subjects WHERE id = 1"))
        for table in ("lectures", "slides", "jobs"):
            assert conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one() == 0
    engine.dispose()


def test_lecture_sha_unique_per_user(tmp_path):
    url = f"sqlite:///{tmp_path}/m.db"
    run_migrations(url)
    engine = make_engine(url)
    insert = text(
        "INSERT INTO lectures (user_id, subject_id, title, original_filename, sha256,"
        " storage_key, size_bytes, page_count, status)"
        " VALUES (:u, :s, 'L', 'l.pdf', 'abc', :k, 10, 1, 'ready')"
    )
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (id, monthly_budget_usd) VALUES (1, 1.0)"))
        conn.execute(text("INSERT INTO users (id, monthly_budget_usd) VALUES (2, 1.0)"))
        conn.execute(text("INSERT INTO subjects (id, user_id, name, name_key) VALUES (1, 1, 'A', 'a')"))
        conn.execute(text("INSERT INTO subjects (id, user_id, name, name_key) VALUES (2, 2, 'A', 'a')"))
        conn.execute(insert, {"u": 1, "s": 1, "k": "k1"})
        conn.execute(insert, {"u": 2, "s": 2, "k": "k2"})  # same sha, other user: fine
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(insert, {"u": 1, "s": 1, "k": "k3"})
    engine.dispose()


def test_migration_0004_cost_estimated(tmp_path):
    from alembic import command
    from alembic.config import Config

    from app.db import BACKEND_DIR

    url = f"sqlite:///{tmp_path}/m.db"
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "0003")
    engine = make_engine(url)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (id, monthly_budget_usd) VALUES (1, 1.0)"))
        conn.execute(
            text(
                "INSERT INTO ai_usage (user_id, operation, model, cost_usd, latency_ms, status)"
                " VALUES (1, 'read_slide', 'm', 0.5, 10, 'ok')"
            )
        )
    command.upgrade(cfg, "head")
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT cost_usd, cost_estimated FROM ai_usage")).all()
    engine.dispose()
    assert len(rows) == 1
    assert float(rows[0][0]) == 0.5
    assert not rows[0][1]


def test_migration_0004_tables_roundtrip(tmp_path):
    from alembic import command
    from alembic.config import Config

    from app.db import BACKEND_DIR

    url = f"sqlite:///{tmp_path}/m.db"
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "0003")
    engine = make_engine(url)
    with engine.begin() as conn:
        _seed_lecture_tree(conn)
    new_tables = {"decks", "cards", "quizzes", "quiz_questions", "quiz_attempts",
                  "lecture_summaries"}

    def tables():
        with engine.connect() as conn:
            return {r[0] for r in conn.execute(text("SELECT name FROM sqlite_master"))}

    command.upgrade(cfg, "head")
    assert new_tables <= tables()
    command.downgrade(cfg, "0003")
    assert not (new_tables & tables())
    with engine.connect() as conn:
        cols = [r[1] for r in conn.execute(text("PRAGMA table_info(ai_usage)"))]
    assert "cost_estimated" not in cols
    command.upgrade(cfg, "head")
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO decks (id, user_id, subject_id, name, name_key)"
                          " VALUES (1, 1, 1, 'D', 'd')"))
        conn.execute(text(
            "INSERT INTO cards (user_id, deck_id, lecture_id, type, front, back, status, origin,"
            " support) VALUES (1, 1, 1, 'qa', 'q', 'a', 'draft', 'ai', 'weak')"))
        assert conn.execute(text("PRAGMA foreign_key_check")).all() == []
        conn.execute(text("DELETE FROM lectures WHERE id = 1"))
        assert conn.execute(text("SELECT lecture_id FROM cards")).scalar_one() is None
        with pytest.raises(IntegrityError):
            conn.execute(text("INSERT INTO decks (user_id, subject_id, name, name_key)"
                              " VALUES (1, 1, 'D2', 'd')"))
    engine.dispose()
