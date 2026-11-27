import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models import LoginSession, User

_hasher = PasswordHasher()
_DUMMY_HASH = _hasher.hash("not-a-real-password")
WINDOW_S = 15 * 60
EMAIL_LIMIT, IP_LIMIT, SIGNUP_LIMIT = 5, 20, 5

# shortcut: per process, in memory; move to the DB if there's ever more than one instance.
_failures: dict[str, deque[float]] = defaultdict(deque)


def _recent(key: str) -> deque[float]:
    q = _failures.get(key)
    if q is None:
        return deque()
    cutoff = time.monotonic() - WINDOW_S
    while q and q[0] < cutoff:
        q.popleft()
    if not q:
        del _failures[key]  # so spray traffic can't grow the dict forever
    return q


def reset_rate_limits() -> None:
    _failures.clear()


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _bad_credentials() -> AppError:
    return AppError(401, "bad_credentials", "Wrong email or password.")


def start_session(db: Session, user: User, settings: Settings, now: datetime) -> str:
    token = secrets.token_urlsafe(32)
    db.add(
        LoginSession(
            user_id=user.id,
            token_hash=_token_hash(token),
            expires_at=now + timedelta(days=settings.session_days),
        )
    )
    db.commit()
    return token


def signup(db: Session, settings: Settings, email: str, password: str, code: str, ip: str) -> User:
    if len(_recent(f"s:{ip}")) >= SIGNUP_LIMIT:
        raise AppError(
            429, "too_many_attempts", "Too many wrong invite codes. Try again in a few minutes."
        )
    expected = settings.signup_code.get_secret_value() if settings.signup_code else ""
    if not expected or not hmac.compare_digest(code.encode(), expected.encode()):
        _failures[f"s:{ip}"].append(time.monotonic())
        raise AppError(403, "bad_signup_code", "That invite code isn't right.")
    if db.scalars(select(User.id).where(User.email == email)).first() is not None:
        raise AppError(409, "email_taken", "That email already has an account.")
    user = User(
        email=email,
        password_hash=_hasher.hash(password),
        monthly_budget_usd=settings.user_monthly_budget_usd,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:  # lost a race with the same email
        db.rollback()
        raise AppError(409, "email_taken", "That email already has an account.") from exc
    return user


def login(db: Session, email: str, password: str, ip: str) -> User:
    if len(_recent(f"e:{email}")) >= EMAIL_LIMIT or len(_recent(f"i:{ip}")) >= IP_LIMIT:
        raise AppError(
            429, "too_many_attempts", "Too many failed logins. Try again in a few minutes."
        )
    user = db.scalars(select(User).where(User.email == email)).first()
    try:
        _hasher.verify(user.password_hash if user and user.password_hash else _DUMMY_HASH, password)
        ok = user is not None and user.password_hash is not None
    except VerifyMismatchError:
        ok = False
    if not ok:
        now = time.monotonic()
        _failures[f"e:{email}"].append(now)
        _failures[f"i:{ip}"].append(now)
        raise _bad_credentials()
    return user


def user_for_token(db: Session, token: str, now: datetime) -> User | None:
    row = db.scalars(select(LoginSession).where(LoginSession.token_hash == _token_hash(token))).first()
    if row is None:
        return None
    if row.expires_at <= now:
        db.delete(row)
        db.commit()
        return None
    return db.get(User, row.user_id)


def end_session(db: Session, token: str) -> None:
    row = db.scalars(select(LoginSession).where(LoginSession.token_hash == _token_hash(token))).first()
    if row is not None:
        db.delete(row)
        db.commit()
