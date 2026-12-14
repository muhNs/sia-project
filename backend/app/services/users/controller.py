"""HTTP controller untuk manajemen pengguna."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import Depends, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from app.database.models.user import User
from app.database.session import get_db
from app.middleware.authentication import authenticate
from app.services.users import service
from app.services.users.schemas import (
    UserCreate,
    UserListQuery,
    UserPage,
    UserResponse,
    UserStatusUpdate,
    UserUpdate,
)

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(authenticate)]
UserIdPath = Annotated[int, Path(ge=1)]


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


def create_user(payload: UserCreate, db: DbSession) -> UserResponse:
    with _http_errors():
        user = service.create_user(db, payload)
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
