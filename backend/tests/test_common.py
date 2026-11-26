import pytest
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db import make_engine, run_migrations
from app.models import Subject, User
from app.services.common import get_owned


def test_get_owned(tmp_path):
    url = f"sqlite:///{tmp_path}/c.db"
    run_migrations(url)
    engine = make_engine(url)
    with Session(engine) as db:
        alice, bob = User(monthly_budget_usd=1.0), User(monthly_budget_usd=1.0)
        db.add_all([alice, bob])
        db.flush()
        mine = Subject(user_id=alice.id, name="A", name_key="a")
        theirs = Subject(user_id=bob.id, name="B", name_key="b")
        db.add_all([mine, theirs])
        db.flush()

        assert get_owned(db, Subject, mine.id, alice, message="Nope.") is mine
        with pytest.raises(AppError) as other:
            get_owned(db, Subject, theirs.id, alice, message="Nope.")
        assert (other.value.status_code, other.value.code, other.value.message) == (
            404,
            "not_found",
            "Nope.",
        )
        with pytest.raises(AppError) as missing:
            get_owned(db, Subject, 9999, alice, message="Nope.")
        assert missing.value.status_code == 404
    engine.dispose()
