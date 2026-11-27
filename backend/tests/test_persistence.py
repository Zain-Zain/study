from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from app.db import make_engine
from app.main import create_app


def test_database_created_and_migrated(settings):
    with TestClient(create_app(settings)) as c:
        assert c.get("/api/health").json()["database"] == "ok"
    engine = make_engine(settings.database_url)
    tables = set(inspect(engine).get_table_names())
    engine.dispose()
    assert {"users", "subjects", "alembic_version"} <= tables


def test_local_user_created_once_across_restarts(settings):
    for _ in range(2):
        with TestClient(create_app(settings)):
            pass
    engine = make_engine(settings.database_url)
    with engine.connect() as conn:
        count = conn.execute(text("select count(*) from users where is_local = true")).scalar()
    engine.dispose()
    assert count == 1
