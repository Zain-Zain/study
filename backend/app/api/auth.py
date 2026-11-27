from datetime import datetime

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.deps import SESSION_COOKIE, get_app_settings, get_current_user, get_db, get_now
from app.models import User
from app.schemas.auth import LoginIn, MeOut, SignupIn, UserOut
from app.services import auth as service

router = APIRouter(prefix="/auth", tags=["auth"])


def _password_only(settings: Settings = Depends(get_app_settings)) -> None:  # noqa: B008
    if settings.auth_mode != "password":
        raise AppError(404, "not_found", "Not found.")


def _client_ip(request: Request) -> str:
    # behind the Cloudflare Worker the socket peer is not the visitor
    return request.headers.get("cf-connecting-ip") or (
        request.client.host if request.client else "unknown"
    )


def _set_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_days * 86400,
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )


@router.post("/signup", status_code=201, response_model=UserOut, dependencies=[Depends(_password_only)])
def signup(
    body: SignupIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
    now: datetime = Depends(get_now),  # noqa: B008
):
    user = service.signup(db, settings, body.email, body.password, body.code, _client_ip(request))
    _set_cookie(response, service.start_session(db, user, settings, now), settings)
    return user


@router.post("/login", response_model=UserOut, dependencies=[Depends(_password_only)])
def login(
    body: LoginIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
    now: datetime = Depends(get_now),  # noqa: B008
):
    user = service.login(db, body.email, body.password, _client_ip(request))
    _set_cookie(response, service.start_session(db, user, settings, now), settings)
    return user


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    db: Session = Depends(get_db),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        service.end_session(db, token)
    response = Response(status_code=204)
    response.delete_cookie(
        SESSION_COOKIE, path="/", httponly=True, samesite="lax", secure=settings.cookie_secure
    )
    return response


@router.get("/me", response_model=MeOut)
def me(
    user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
):
    return MeOut(id=user.id, email=user.email, auth_mode=settings.auth_mode)
