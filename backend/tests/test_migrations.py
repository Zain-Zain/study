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
        # chunks_fts and its shadow tables are raw FTS5, not mapped models
        opts = {"include_name": lambda name, type_, _: not (name or "").startswith("chunks_fts")}
        diff = compare_metadata(MigrationContext.configure(conn, opts=opts), Base.metadata)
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


def _alembic_cfg(url):
    from alembic.config import Config

    from app.db import BACKEND_DIR

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def test_migration_0005_reviews_and_new_cards_setting(tmp_path):
    from alembic import command

    url = f"sqlite:///{tmp_path}/m.db"
    cfg = _alembic_cfg(url)
    command.upgrade(cfg, "0004")
    engine = make_engine(url)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (id, monthly_budget_usd) VALUES (1, 1.0)"))
        conn.execute(text("INSERT INTO subjects (user_id, name, name_key) VALUES (1, 'A', 'a')"))
    command.upgrade(cfg, "head")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT new_cards_per_day FROM users")).scalar_one() == 20
        cols = {r[1] for r in conn.execute(text("PRAGMA table_info(reviews)"))}
        idx = {
            r[1]: [c[2] for c in conn.execute(text(f"PRAGMA index_info({r[1]})"))]
            for r in conn.execute(text("PRAGMA index_list(reviews)"))
        }
    assert cols == {
        "id", "user_id", "card_id", "rating", "response_ms", "reviewed_at",
        "easiness_before", "easiness_after", "repetitions_before", "repetitions_after",
        "interval_before", "interval_after", "due_before", "due_after",
    }
    assert ["user_id", "reviewed_at"] in idx.values()
    command.downgrade(cfg, "0004")
    with engine.connect() as conn:
        names = {r[0] for r in conn.execute(text("SELECT name FROM sqlite_master"))}
        ucols = {r[1] for r in conn.execute(text("PRAGMA table_info(users)"))}
        # downgrade must not cascade-delete rows that reference users
        assert conn.execute(text("SELECT COUNT(*) FROM subjects")).scalar_one() == 1
    engine.dispose()
    assert "reviews" not in names
    assert "new_cards_per_day" not in ucols


def test_deleting_card_deletes_its_reviews(tmp_path):
    url = f"sqlite:///{tmp_path}/m.db"
    run_migrations(url)
    engine = make_engine(url)
    with engine.begin() as conn:
        _seed_lecture_tree(conn)
        conn.execute(text("INSERT INTO decks (id, user_id, subject_id, name, name_key)"
                          " VALUES (1, 1, 1, 'D', 'd')"))
        conn.execute(text(
            "INSERT INTO cards (id, user_id, deck_id, type, front, back, status, origin,"
            " support) VALUES (1, 1, 1, 'qa', 'q', 'a', 'approved', 'ai', 'supported')"))
        conn.execute(text(
            "INSERT INTO reviews (user_id, card_id, rating, reviewed_at, easiness_before,"
            " easiness_after, repetitions_before, repetitions_after, interval_before,"
            " interval_after, due_after) VALUES (1, 1, 4, '2026-11-27 09:00:00', 2.5, 2.5,"
            " 0, 1, 0, 1, '2026-11-28 09:00:00')"))
        assert conn.execute(text("SELECT COUNT(*) FROM reviews")).scalar_one() == 1
        conn.execute(text("DELETE FROM cards WHERE id = 1"))
        assert conn.execute(text("SELECT COUNT(*) FROM reviews")).scalar_one() == 0
    engine.dispose()


def test_migration_0006_keeps_rows_and_roundtrips(tmp_path):
    from alembic import command

    url = f"sqlite:///{tmp_path}/m.db"
    cfg = _alembic_cfg(url)
    command.upgrade(cfg, "0005")
    engine = make_engine(url)
    with engine.begin() as conn:
        _seed_lecture_tree(conn)
    command.upgrade(cfg, "head")
    with engine.begin() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM slides")).scalar_one() == 1
        assert conn.execute(text("SELECT COUNT(*) FROM lectures")).scalar_one() == 1
        conn.execute(text(
            "INSERT INTO chunks (user_id, lecture_id, slide_number, position, text)"
            " VALUES (1, 1, 1, 0, 'gradient descent')"))
        hit = "SELECT COUNT(*) FROM chunks_fts WHERE chunks_fts MATCH 'gradient'"
        assert conn.execute(text(hit)).scalar_one() == 1
    command.downgrade(cfg, "0005")
    with engine.connect() as conn:
        names = {r[0] for r in conn.execute(text("SELECT name FROM sqlite_master"))}
        assert conn.execute(text("SELECT COUNT(*) FROM slides")).scalar_one() == 1
    assert not {"chunks", "chunks_fts", "conversations", "messages"} & names
    assert not {n for n in names if n.startswith("chunks_fts")}
    command.upgrade(cfg, "head")
    engine.dispose()


def test_0007_dedupes_chunks_and_adds_unique_index(tmp_path):
    from alembic import command
    from alembic.config import Config

    from app.db import BACKEND_DIR

    url = f"sqlite:///{tmp_path}/m.db"
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "0006")
    engine = make_engine(url)
    with engine.begin() as conn:
        _seed_lecture_tree(conn)
        for t in ("a", "a2", "b"):
            conn.execute(text(
                "INSERT INTO chunks (user_id, lecture_id, slide_number, position, text)"
                f" VALUES (1, 1, 1, {1 if t == 'b' else 0}, '{t}')"
            ))
    command.upgrade(cfg, "0007")
    with engine.connect() as conn:
        assert [r[0] for r in conn.execute(text("SELECT text FROM chunks ORDER BY id"))] == ["a", "b"]
        assert conn.execute(text("SELECT COUNT(*) FROM slides")).scalar_one() == 1
        assert conn.execute(text(
            "SELECT COUNT(*) FROM sqlite_master WHERE name='uq_chunks_lecture_slide_position'"
        )).scalar_one() == 1
        assert conn.execute(text(
            "SELECT COUNT(*) FROM chunks_fts WHERE chunks_fts MATCH 'a2'")).scalar_one() == 0
    command.downgrade(cfg, "0006")
    with engine.connect() as conn:
        assert conn.execute(text(
            "SELECT COUNT(*) FROM sqlite_master WHERE name='uq_chunks_lecture_slide_position'"
        )).scalar_one() == 0
        assert conn.execute(text("SELECT COUNT(*) FROM chunks")).scalar_one() == 2
    engine.dispose()
