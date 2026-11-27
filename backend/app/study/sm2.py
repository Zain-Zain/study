"""SM-2 scheduling, pure functions with no database access."""
import math
from dataclasses import dataclass
from datetime import datetime, timedelta

MIN_EASINESS = 1.3


@dataclass(frozen=True)
class Sm2State:
    easiness: float
    repetitions: int
    interval_days: int


def apply_rating(state: Sm2State, rating: int) -> Sm2State:
    if not 0 <= rating <= 5:
        raise ValueError("rating must be between 0 and 5")
    miss = 5 - rating
    easiness = state.easiness + (0.1 - miss * (0.08 + miss * 0.02))
    easiness = round(max(MIN_EASINESS, easiness), 4)
    if rating < 3:
        return Sm2State(easiness, 0, 1)
    if state.repetitions == 0:
        interval = 1
    elif state.repetitions == 1:
        interval = 6
    else:
        # half-up, using the easiness from before this rating
        interval = max(1, math.floor(state.interval_days * state.easiness + 0.5))
    return Sm2State(easiness, state.repetitions + 1, interval)


def next_due(reviewed_at: datetime, interval_days: int) -> datetime:
    return reviewed_at + timedelta(days=interval_days)


def preview(state: Sm2State) -> dict[int, int]:
    return {q: apply_rating(state, q).interval_days for q in range(6)}
