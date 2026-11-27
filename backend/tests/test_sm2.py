from datetime import UTC, datetime

import pytest

from app.study.sm2 import Sm2State, apply_rating, next_due, preview


def test_first_reviews():
    s = Sm2State(2.5, 0, 0)
    assert apply_rating(s, 4) == Sm2State(2.5, 1, 1)
    assert apply_rating(Sm2State(2.5, 1, 1), 4) == Sm2State(2.5, 2, 6)
    assert apply_rating(Sm2State(2.5, 2, 6), 4) == Sm2State(2.5, 3, 15)


def test_easiness_changes():
    assert apply_rating(Sm2State(2.5, 0, 0), 5).easiness == pytest.approx(2.6)
    assert apply_rating(Sm2State(2.5, 0, 0), 3).easiness == pytest.approx(2.36)
    assert apply_rating(Sm2State(2.5, 0, 0), 0).easiness == pytest.approx(1.7)


def test_fail_resets_and_floor():
    assert apply_rating(Sm2State(2.5, 5, 40), 2) == Sm2State(pytest.approx(2.18), 0, 1)
    assert apply_rating(Sm2State(1.3, 3, 10), 0).easiness == 1.3


def test_interval_uses_old_easiness_and_half_up():
    # 5 * 2.5 = 12.5 -> 13 (half up; banker's round() would give 12)
    assert apply_rating(Sm2State(2.5, 2, 5), 4).interval_days == 13


def test_preview_and_due():
    assert preview(Sm2State(2.5, 2, 6)) == {0: 1, 1: 1, 2: 1, 3: 15, 4: 15, 5: 15}
    t = datetime(2026, 11, 27, 9, 0, tzinfo=UTC)
    assert next_due(t, 6) == datetime(2026, 12, 3, 9, 0, tzinfo=UTC)


def test_bad_rating():
    with pytest.raises(ValueError):
        apply_rating(Sm2State(2.5, 0, 0), 6)
