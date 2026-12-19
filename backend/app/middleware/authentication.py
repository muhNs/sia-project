from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    ACCESS_COOKIE_NAME,
    TokenExpiredError,
    TokenValidationError,
    decode_token,
)
from app.database.models.auth_session import AuthSession
from app.database.models.branch import Branch
from app.database.models.enums import UserRole
from app.database.models.user import User
from app.database.session import get_db

DbSession = Annotated[Session, Depends(get_db)]
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Sesi autentikasi tidak valid.",
    )


def _as_naive_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


def validate_browser_request(request: Request) -> None:
    if request.method not in UNSAFE_METHODS:
        return

    settings = get_settings()
    origin = request.headers.get("origin")
    requested_with = request.headers.get("x-requested-with")
    if origin not in settings.cors_origins or requested_with != "XMLHttpRequest":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Origin atau header request tidak diizinkan.",
        )


def authenticate(request: Request, db: DbSession) -> User:
    access_token = request.cookies.get(ACCESS_COOKIE_NAME)
    if not access_token:
        raise _unauthorized()

    try:
        claims = decode_token(access_token, "access")
    except (TokenExpiredError, TokenValidationError) as exc:
        raise _unauthorized() from exc

    row = db.execute(
        select(AuthSession, User, Branch.status)
        .join(User, User.id == AuthSession.user_id)
        .outerjoin(Branch, Branch.id == User.branch_id)
        .where(
            AuthSession.session_id == claims["sid"],
            AuthSession.user_id == int(claims["sub"]),
        )
    ).one_or_none()
    if row is None:
        raise _unauthorized()

    auth_session, user, branch_active = row
    if (
        auth_session.revoked_at is not None
        or _as_naive_utc(auth_session.expires_at) <= datetime.now(UTC).replace(tzinfo=None)
        or not user.status
        or (user.role == UserRole.ACCOUNTANT and not branch_active)
    ):
        raise _unauthorized()
    db.info["authenticated_session_id"] = auth_session.session_id
    return user


get_current_user = authenticate
