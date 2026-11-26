from datetime import UTC, datetime, timedelta, timezone

import pytest
from sqlalchemy.exc import StatementError
from sqlalchemy.orm import Session

from app.db import make_engine, run_migrations
from app.models import Subject, User


def _session(tmp_path):
    url = f"sqlite:///{tmp_path}/d.db"
    run_migrations(url)
    return make_engine(url)


def test_naive_datetime_rejected(tmp_path):
    engine = _session(tmp_path)
    with Session(engine) as db:
        user = User(monthly_budget_usd=1.0)
        db.add(user)
        db.flush()
        db.add(
            Subject(
                user_id=user.id, name="A", name_key="a", updated_at=datetime(2026, 1, 1)
            )
        )
        with pytest.raises(StatementError, match="naive datetime"):
            db.flush()
    engine.dispose()


def test_aware_datetime_converted_to_utc(tmp_path):
    engine = _session(tmp_path)
    stamp = datetime(2026, 1, 1, 12, tzinfo=timezone(timedelta(hours=2)))
    with Session(engine) as db:
        user = User(monthly_budget_usd=1.0)
        db.add(user)
        db.flush()
        subject = Subject(user_id=user.id, name="A", name_key="a", updated_at=stamp)
        db.add(subject)
        db.flush()
        db.expire(subject)
        assert subject.updated_at == datetime(2026, 1, 1, 10, tzinfo=UTC)
    engine.dispose()
