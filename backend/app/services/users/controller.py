"""HTTP controller untuk manajemen pengguna."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import Depends, HTTPException, Path, Query, Request, status
from sqlalchemy.orm import Session

from app.database.models.enums import UserRole
from app.database.models.user import User
from app.database.session import get_db
from app.middleware.authentication import authenticate
from app.middleware.authorization import require_roles
from app.services.users import service
from app.services.users.schemas import (
    UserCreate,
    UserListQuery,
    UserPage,
    UserPasswordReset,
    UserResponse,
    UserStatusUpdate,
    UserUpdate,
)

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(authenticate)]
UserIdPath = Annotated[int, Path(ge=1)]
_require_admin = require_roles(UserRole.ADMIN)


def require_admin(request: Request, user: CurrentUser) -> User:
    try:
        return _require_admin(user)
    except HTTPException:
        raw_id = request.path_params.get("user_id", "")
        target_id = int(raw_id) if raw_id.isascii() and raw_id.isdecimal() and len(raw_id) <= 10 else None
        is_reset = request.scope["route"].name == "reset_password"
        service.audit_user_event(
            "user.password_reset" if is_reset else "user.privilege_denied",
            actor_id=user.id,
            target_id=target_id,
            outcome="forbidden",
        )
        raise


@contextmanager
def _http_errors() -> Iterator[None]:
    try:
        yield
    except service.UserNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except service.UserConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


def list_users(
    query: Annotated[UserListQuery, Query()],
    db: DbSession,
) -> UserPage:
    result = service.list_users(db, query)
    return UserPage(
        items=[UserResponse.from_user(user) for user in result.users],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
        total_pages=result.total_pages,
    )


def get_user_by_id(user_id: UserIdPath, db: DbSession) -> UserResponse:
    with _http_errors():
        user = service.get_user_by_id(db, user_id)
    return UserResponse.from_user(user)


def create_user(payload: UserCreate, actor: CurrentUser, db: DbSession) -> UserResponse:
    with _http_errors():
        user = service.create_user(db, payload, actor_id=actor.id)
    return UserResponse.from_user(user)


def update_user(
    user_id: UserIdPath,
    payload: UserUpdate,
    actor: CurrentUser,
    db: DbSession,
) -> UserResponse:
    with _http_errors():
        user = service.update_user(db, user_id, payload, actor_id=actor.id)
    return UserResponse.from_user(user)


def update_user_status(
    user_id: UserIdPath,
    payload: UserStatusUpdate,
    actor: CurrentUser,
    db: DbSession,
) -> UserResponse:
    with _http_errors():
        user = service.update_user_status(db, user_id, payload, actor_id=actor.id)
    return UserResponse.from_user(user)


def reset_password(
    user_id: UserIdPath,
    payload: UserPasswordReset,
    actor: CurrentUser,
    db: DbSession,
) -> None:
    try:
        with _http_errors():
            service.reset_password(db, user_id, payload, actor_id=actor.id)
    except service.PasswordResetForbiddenError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except service.PasswordResetRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
    except service.PasswordResetUnchangedError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except service.PasswordResetStorageError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc
