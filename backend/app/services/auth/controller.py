from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    ACCESS_COOKIE_NAME,
    ACCESS_COOKIE_PATH,
    REFRESH_COOKIE_NAME,
    REFRESH_COOKIE_PATH,
)
from app.database.models.user import User
from app.database.session import get_db
from app.middleware.authentication import authenticate
from app.services.auth import service
from app.services.auth.schemas import LoginRequest, UserProfile

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(authenticate)]


def _remaining_seconds(expires_at: datetime) -> int:
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    return max(0, int((expires_at - datetime.now(UTC)).total_seconds()))


def _set_auth_cookies(
    response: Response,
    access_token: str,
    refresh_token: str,
    session_expires_at: datetime,
) -> None:
    settings = get_settings()
    remaining = _remaining_seconds(session_expires_at)
    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=access_token,
        max_age=min(settings.access_token_minutes * 60, remaining),
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
        path=ACCESS_COOKIE_PATH,
    )
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=remaining,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
        path=REFRESH_COOKIE_PATH,
    )


def _delete_auth_cookies(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        ACCESS_COOKIE_NAME,
        path=ACCESS_COOKIE_PATH,
        secure=settings.auth_cookie_secure,
        httponly=True,
        samesite="lax",
    )
    response.delete_cookie(
        REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        secure=settings.auth_cookie_secure,
        httponly=True,
        samesite="lax",
    )


def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: DbSession,
) -> UserProfile:
    ip_address = request.client.host if request.client is not None else "unknown"
    try:
        result = service.login(db, payload, ip_address)
    except service.InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email atau password tidak valid.",
        ) from exc
    except service.LoginRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc

    _set_auth_cookies(
        response,
        result.access_token,
        result.refresh_token,
        result.session_expires_at,
    )
    return UserProfile.model_validate(result.user)


def session(user: CurrentUser) -> UserProfile:
    return UserProfile.model_validate(user)


def refresh(request: Request, response: Response, db: DbSession) -> None:
    refresh_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesi autentikasi tidak valid.",
        )
    try:
        result = service.refresh(db, refresh_token)
    except service.InvalidSessionError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesi autentikasi tidak valid.",
        ) from exc

    _set_auth_cookies(
        response,
        result.access_token,
        result.refresh_token,
        result.session_expires_at,
    )


def logout(request: Request, response: Response, db: DbSession) -> None:
    service.logout(
        db,
        request.cookies.get(ACCESS_COOKIE_NAME),
        request.cookies.get(REFRESH_COOKIE_NAME),
    )
    _delete_auth_cookies(response)
