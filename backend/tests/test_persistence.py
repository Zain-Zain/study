import sqlite3

from fastapi.testclient import TestClient

from app.main import create_app


def test_database_created_and_migrated(settings):
    with TestClient(create_app(settings)) as c:
        assert c.get("/api/health").json()["database"] == "ok"
    db_path = settings.database_url.removeprefix("sqlite:///")
    tables = {
        r[0]
        for r in sqlite3.connect(db_path).execute(
            "select name from sqlite_master where type='table'"
        )
    }
    assert {"users", "subjects", "alembic_version"} <= tables


def test_local_user_created_once_across_restarts(settings):
    for _ in range(2):
        with TestClient(create_app(settings)):
            pass
    db_path = settings.database_url.removeprefix("sqlite:///")
    count = (
        sqlite3.connect(db_path)
        .execute("select count(*) from users where is_local = 1")
        .fetchone()[0]
    )
    assert count == 1
