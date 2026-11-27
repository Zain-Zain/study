from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.db import make_engine, run_migrations
from app.main import create_app


@pytest.fixture
def settings(tmp_path):
    return Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path}/app.db",
        uploads_dir=tmp_path / "uploads",
        anthropic_api_key=None,
        jobs_worker_enabled=False,
    )


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture
def factory(settings):
    run_migrations(settings.database_url)
    engine = make_engine(settings.database_url)
    yield sessionmaker(engine, expire_on_commit=False)
    engine.dispose()


REAL_DB = Path(__file__).resolve().parents[1] / "data" / "app.db"


@pytest.fixture(scope="session", autouse=True)
def _real_database_untouched():
    """Fail the run if any test creates or modifies the developer's real database."""

    def stamp():
        return REAL_DB.stat().st_mtime_ns if REAL_DB.exists() else None

    before = stamp()
    yield
    assert stamp() == before, f"tests touched the real database at {REAL_DB}"


@pytest.fixture
def db(factory):
    with factory() as session:
        yield session


@pytest.fixture(autouse=True)
def _reset_ai_service():
    """The job handler's service is module-level; never let one test leak into the next."""
    from app.services.slide_reading import set_ai_service

    yield
    set_ai_service(None)
