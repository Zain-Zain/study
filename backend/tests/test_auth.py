from datetime import timedelta

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select, text

from app.core.config import Settings
from app.db import BACKEND_DIR, make_engine, utcnow
from app.main import create_app
from app.models import LoginSession
from app.services import auth as auth_service
from tests.conftest import PG_URL

H = {"Origin": "http://testserver"}
PW = "correct horse battery"


@pytest.fixture(autouse=True)
def _clean_limits():
    auth_service.reset_rate_limits()
    yield
    auth_service.reset_rate_limits()


@pytest.fixture
def pw_settings(settings):
    return settings.model_copy(
        update={"auth_mode": "password", "signup_code": SecretStr("letmein"), "cookie_secure": False}
    )


@pytest.fixture
def pw(pw_settings):
    with TestClient(create_app(pw_settings)) as c:
        yield c


def signup(c, email="a@example.com", code="letmein", password=PW):
    return c.post(
        "/api/auth/signup",
        json={"email": email, "password": password, "code": code},
        headers=H,
    )


def test_signup_code_rules(pw, pw_settings):
    assert pw.post("/api/auth/signup", json={"email": "a@b.co", "password": PW}, headers=H
                   ).json()["error"]["code"] == "bad_signup_code"
    r = signup(pw, code="nope")
    assert r.status_code == 403 and r.json()["error"]["code"] == "bad_signup_code"
    r = signup(pw, email="  Mixed@Example.COM ")
    assert r.status_code == 201 and r.json()["email"] == "mixed@example.com"
    assert pw.get("/api/auth/me").json()["email"] == "mixed@example.com"
    # no code configured at all: nobody gets in
    pw.app.state.settings = pw_settings.model_copy(update={"signup_code": None})
    assert signup(pw, email="z@example.com", code="").status_code == 403


def test_signup_validation(pw):
    assert signup(pw, email="nope").status_code == 422
    assert signup(pw, password="short").status_code == 422
    assert signup(pw, email="a" * 250 + "@b.co").status_code == 422


def test_duplicate_email(pw):
    assert signup(pw).status_code == 201
    r = signup(pw, email="A@Example.com")
    assert r.status_code == 409 and r.json()["error"]["code"] == "email_taken"


def test_login_success_and_failure(pw):
    signup(pw)
    pw.cookies.clear()
    assert pw.get("/api/auth/me").status_code == 401
    bad = pw.post("/api/auth/login", json={"email": "a@example.com", "password": "wrong-pass-1"},
                  headers=H)
    ghost = pw.post("/api/auth/login", json={"email": "x@example.com", "password": "wrong-pass-1"},
                    headers=H)
    assert bad.status_code == ghost.status_code == 401
    assert bad.json() == ghost.json()
    assert bad.json()["error"]["code"] == "bad_credentials"
    ok = pw.post("/api/auth/login", json={"email": "a@example.com", "password": PW}, headers=H)
    assert ok.status_code == 200 and ok.json()["email"] == "a@example.com"
    me = pw.get("/api/auth/me").json()
    assert me["auth_mode"] == "password" and me["id"] == ok.json()["id"]


def test_rate_limit_on_sixth_failure(pw):
    signup(pw)
    body = {"email": "a@example.com", "password": "wrong-pass-1"}
    for _ in range(5):
        assert pw.post("/api/auth/login", json=body, headers=H).status_code == 401
    r = pw.post("/api/auth/login", json=body, headers=H)
    assert r.status_code == 429 and r.json()["error"]["code"] == "too_many_attempts"
    # even the right password is refused while locked out
    assert pw.post("/api/auth/login", json={**body, "password": PW}, headers=H).status_code == 429


def test_cookie_flags(pw_settings):
    s = pw_settings.model_copy(update={"cookie_secure": True})
    with TestClient(create_app(s), base_url="https://testserver") as c:
        r = c.post("/api/auth/signup",
                   json={"email": "a@example.com", "password": PW, "code": "letmein"},
                   headers={"Origin": "https://testserver"})
    cookie = r.headers["set-cookie"].lower()
    assert cookie.startswith("session=")
    for flag in ("httponly", "samesite=lax", "path=/", "secure", f"max-age={30 * 86400}"):
        assert flag in cookie


def test_logout_kills_session(pw):
    signup(pw)
    token = pw.cookies["session"]
    assert pw.post("/api/auth/logout", headers=H).status_code == 204
    pw.cookies.set("session", token)  # a stolen copy no longer works
    assert pw.get("/api/auth/me").status_code == 401
    with pw.app.state.session_factory() as db:
        assert db.scalars(select(LoginSession)).all() == []


def test_signup_code_guessing_is_limited(pw):
    for _ in range(5):
        assert signup(pw, code="nope").status_code == 403
    r = signup(pw, code="letmein")  # even the right code waits out the lockout
    assert r.status_code == 429 and r.json()["error"]["code"] == "too_many_attempts"
    auth_service.reset_rate_limits()
    assert signup(pw).status_code == 201


def test_limiter_forgets_old_entries(monkeypatch):
    auth_service._failures["i:1.2.3.4"].append(auth_service.time.monotonic() - auth_service.WINDOW_S - 1)
    assert len(auth_service._recent("i:1.2.3.4")) == 0
    assert "i:1.2.3.4" not in auth_service._failures
    assert len(auth_service._recent("never-seen")) == 0
    assert "never-seen" not in auth_service._failures


def test_expired_session(pw):
    signup(pw)
    with pw.app.state.session_factory() as db:
        row = db.scalars(select(LoginSession)).one()
        row.expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    r = pw.get("/api/auth/me")
    assert r.status_code == 401 and r.json()["error"]["code"] == "not_authenticated"
    with pw.app.state.session_factory() as db:
        assert db.scalars(select(LoginSession)).all() == []  # expired row deleted on lookup


def test_users_cannot_see_each_others_subjects(pw_settings):
    with TestClient(create_app(pw_settings)) as a, TestClient(a.app) as b:
        signup(a, "a@example.com")
        signup(b, "b@example.com")
        sid = a.post("/api/subjects", json={"name": "Maths"}, headers=H).json()["id"]
        assert a.get(f"/api/subjects/{sid}").status_code == 200
        assert b.get(f"/api/subjects/{sid}").status_code == 404
        assert b.get("/api/subjects").json() == []


def test_unauthenticated_api_and_docs_off(pw):
    r = pw.get("/api/subjects")
    assert r.status_code == 401 and r.json()["error"]["code"] == "not_authenticated"
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert pw.get(path).status_code == 404
    assert pw.get("/api/health").status_code == 200
    assert not hasattr(pw.app.state, "local_user_id")


def test_csrf_origin_check(pw):
    body = {"email": "a@example.com", "password": PW, "code": "letmein"}
    r = pw.post("/api/auth/signup", json=body)
    assert r.status_code == 403 and r.json()["error"]["code"] == "bad_origin"
    r = pw.post("/api/auth/signup", json=body, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403
    assert pw.post("/api/auth/signup", json=body, headers=H).status_code == 201
    assert pw.get("/api/auth/me").status_code == 200  # safe methods need no Origin


def test_listed_cors_origin_is_allowed(pw_settings):
    s = pw_settings.model_copy(update={"cors_origins": ["https://app.example"]})
    with TestClient(create_app(s)) as c:
        r = c.post("/api/auth/signup",
                   json={"email": "a@example.com", "password": PW, "code": "letmein"},
                   headers={"Origin": "https://app.example"})
    assert r.status_code == 201


def test_local_mode_unchanged(client):
    assert client.post("/api/auth/signup", json={"email": "a@b.co", "password": PW,
                                                 "code": "x"}).status_code == 404
    assert client.post("/api/auth/login", json={"email": "a@b.co", "password": PW}
                       ).status_code == 404
    me = client.get("/api/auth/me").json()
    assert me["id"] == client.app.state.local_user_id and me["auth_mode"] == "local"
    assert client.post("/api/subjects", json={"name": "S"}).status_code == 201
    assert client.get("/docs").status_code == 200


def test_skip_startup_migrations(tmp_path):
    s = Settings(_env_file=None, database_url=f"sqlite:///{tmp_path}/x.db",
                 uploads_dir=tmp_path / "u", jobs_worker_enabled=False,
                 run_migrations_on_startup=False)
    # no tables exist, so ensure_local_user must fail: proof migrations were skipped
    with pytest.raises(Exception, match="no such table"), TestClient(create_app(s)):
        pass


def test_0008_round_trip_keeps_rows(tmp_path):
    url = PG_URL or f"sqlite:///{tmp_path}/m.db"
    if PG_URL:
        engine = make_engine(PG_URL)
        with engine.begin() as conn:
            conn.execute(text("DROP SCHEMA public CASCADE"))
            conn.execute(text("CREATE SCHEMA public"))
        engine.dispose()
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "0007")
    engine = make_engine(url)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (id, email, monthly_budget_usd) VALUES (1,'a@b.co',1.0)"))
        conn.execute(text("INSERT INTO subjects (user_id, name, name_key) VALUES (1,'A','a')"))
    command.upgrade(cfg, "0008")
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO sessions (user_id, token_hash, expires_at)"
                          " VALUES (1,'h','2030-01-01 00:00:00')"))
    command.downgrade(cfg, "0007")
    command.upgrade(cfg, "head")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM users")).scalar_one() == 1
        assert conn.execute(text("SELECT COUNT(*) FROM subjects")).scalar_one() == 1
        assert conn.execute(text("SELECT COUNT(*) FROM sessions")).scalar_one() == 0
    engine.dispose()



def test_rate_limit_uses_cf_connecting_ip(pw):
    signup(pw)
    for n in range(20):  # 20 failures from one visitor (different emails) lock that IP only
        r = pw.post(
            "/api/auth/login",
            json={"email": f"x{n}@example.com", "password": "wrong-pass-1"},
            headers={**H, "CF-Connecting-IP": "1.2.3.4"},
        )
        assert r.status_code == 401
    body = {"email": "a@example.com", "password": PW}
    locked = pw.post("/api/auth/login", json=body, headers={**H, "CF-Connecting-IP": "1.2.3.4"})
    assert locked.status_code == 429
    other = pw.post("/api/auth/login", json=body, headers={**H, "CF-Connecting-IP": "5.6.7.8"})
    assert other.status_code == 200
