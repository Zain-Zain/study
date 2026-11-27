import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.db import make_engine, run_migrations
from app.main import create_app

PG_URL = os.environ.get("TEST_DATABASE_URL")
on_postgres = pytest.mark.skipif(not PG_URL, reason="needs TEST_DATABASE_URL (Postgres)")


@pytest.fixture
def settings(tmp_path):
    if PG_URL:
        engine = make_engine(PG_URL)
        with engine.begin() as conn:
            conn.execute(text("DROP SCHEMA public CASCADE"))
            conn.execute(text("CREATE SCHEMA public"))
        engine.dispose()
    return Settings(
        _env_file=None,
        database_url=PG_URL or f"sqlite:///{tmp_path}/app.db",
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


def pytest_collection_modifyitems(config, items):
    """Live tests spend real credit, so they only run when asked for by name."""
    if os.environ.get("LECTURE_STUDY_LIVE") == "1":
        return
    skip = pytest.mark.skip(reason="set LECTURE_STUDY_LIVE=1 and run with -m live")
    for item in items:
        if item.get_closest_marker("live"):
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def _no_real_anthropic_client(request, monkeypatch):
    """A normal test may only talk to a mock transport, never build a real client."""
    if request.node.get_closest_marker("live"):
        return
    from app.ai.service import AnthropicService

    real_get_client = AnthropicService._get_client

    def guarded(self):
        if self._client is None and self._http_client is None:
            raise RuntimeError("test tried to build a real Anthropic client")
        return real_get_client(self)

    monkeypatch.setattr(AnthropicService, "_get_client", guarded)


def _fake_embed(texts):
    """Deterministic bag-of-words vectors; the real model is never loaded in tests."""
    import re
    import zlib

    out = []
    for t in texts:
        v = [0.0] * 64
        for w in re.findall(r"[a-z0-9]+", t.lower()):
            v[zlib.crc32(w.encode()) % 64] += 1.0
        out.append(v)
    return out


@pytest.fixture(autouse=True)
def _fake_embedder():
    from app.retrieval import index
    from app.retrieval.embed import set_embedder

    set_embedder(_fake_embed)
    index._attempted.clear()
    yield
    set_embedder(None)
