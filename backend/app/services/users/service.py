"""Aturan bisnis dan transaksi database untuk manajemen pengguna."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import ColumnElement, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.database.models.auth_session import AuthSession
from app.database.models.enums import UserRole
from app.database.models.user import User
from app.services.users.schemas import (
    UserCreate,
    UserListQuery,
    UserStatus,
    UserStatusUpdate,
    UserUpdate,
)


class UserNotFoundError(Exception):
    pass


class UserConflictError(Exception):
    pass


@dataclass(frozen=True)
class UserListResult:
    users: Sequence[User]
    total: int
    page: int
    page_size: int
    total_pages: int


def _is_email_unique_violation(exc: IntegrityError) -> bool:
    original = exc.orig
    message = str(original).lower()
    mysql_code = original.args[0] if original.args else None
    constraint_name = getattr(getattr(original, "diag", None), "constraint_name", None)
    normalized_constraint = str(constraint_name or "").lower()
    return (
        "users.email" in message
        or "uq_users_email" in message
        or "uq_users_email" in normalized_constraint
        or (mysql_code == 1062 and "email" in message)
    )


@contextmanager
def _user_write(db: Session) -> Iterator[None]:
    try:
        yield
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_email_unique_violation(exc):
            raise UserConflictError("Email sudah digunakan.") from exc
        raise
    except Exception:
        db.rollback()
        raise


def _utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None, microsecond=0)


def _filters(query: UserListQuery) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if query.search:
        conditions.append(
            or_(
                User.nama.icontains(query.search, autoescape=True),
                User.email.icontains(query.search, autoescape=True),
            )
        )
    if query.role != "ALL":
        conditions.append(User.role == query.role)
    if query.status != "ALL":
        conditions.append(User.status.is_(query.status == UserStatus.ACTIVE))
    return conditions


def list_users(db: Session, query: UserListQuery) -> UserListResult:
    conditions = _filters(query)
    total = db.scalar(select(func.count()).select_from(User).where(*conditions)) or 0
    total_pages = max(1, (total + query.page_size - 1) // query.page_size)
    effective_page = min(query.page, total_pages)
    statement = (
        select(User)
        .where(*conditions)
        .order_by(User.id)
        .offset((effective_page - 1) * query.page_size)
        .limit(query.page_size)
    )
    return UserListResult(
        users=db.scalars(statement).all(),
        total=total,
        page=effective_page,
        page_size=query.page_size,
        total_pages=total_pages,
    )


def get_user_by_id(
    db: Session,
    user_id: int,
    *,
    for_update: bool = False,
) -> User:
    user = db.get(
        User,
        user_id,
        with_for_update=for_update,
        populate_existing=for_update,
    )
    if user is None:
        raise UserNotFoundError("Pengguna tidak ditemukan.")
    return user


def _ensure_email_available(db: Session, email: str, *, exclude_user_id: int | None = None) -> None:
    statement = select(User.id).where(func.lower(User.email) == email.lower())
    if exclude_user_id is not None:
        statement = statement.where(User.id != exclude_user_id)
    if db.scalar(statement.limit(1)) is not None:
        raise UserConflictError("Email sudah digunakan.")


def _lock_user_change_context(db: Session, user_id: int) -> tuple[User, int]:
    admins = db.scalars(
        select(User)
        .where(User.role == UserRole.ADMIN)
        .order_by(User.id)
        .with_for_update()
    ).all()
    user = get_user_by_id(db, user_id, for_update=True)
    active_admin_count = sum(admin.status for admin in admins)
    return user, active_admin_count


def _validate_admin_change(
    user: User,
    *,
    actor_id: int,
    new_role: UserRole,
    new_status: bool,
    active_admin_count: int,
) -> None:
    if actor_id == user.id and (new_role != UserRole.ADMIN or not new_status):
        raise UserConflictError(
            "Admin tidak dapat menonaktifkan atau menurunkan role akunnya sendiri."
        )

    removes_active_admin = (
        user.role == UserRole.ADMIN
        and user.status
        and (new_role != UserRole.ADMIN or not new_status)
    )
    if removes_active_admin and active_admin_count <= 1:
        raise UserConflictError("Sistem harus memiliki minimal satu Admin aktif.")


def _revoke_active_sessions(db: Session, user_id: int) -> None:
    db.execute(
        update(AuthSession)
        .where(
            AuthSession.user_id == user_id,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=_utc_now())
    )


def create_user(db: Session, payload: UserCreate) -> User:
    email = str(payload.email).lower()
    user = User(
        nama=payload.name,
        email=email,
        password_hash=hash_password(payload.password.get_secret_value()),
        role=payload.role,
        status=True,
    )
    with _user_write(db):
        _ensure_email_available(db, email)
        db.add(user)
        db.flush()
        db.refresh(user)
    return user


def update_user(
    db: Session,
    user_id: int,
    payload: UserUpdate,
    *,
    actor_id: int,
) -> User:
    with _user_write(db):
        user, active_admin_count = _lock_user_change_context(db, user_id)
        email = str(payload.email).lower()
        new_status = payload.status == UserStatus.ACTIVE
        _validate_admin_change(
            user,
            actor_id=actor_id,
            new_role=payload.role,
            new_status=new_status,
            active_admin_count=active_admin_count,
        )
        _ensure_email_available(db, email, exclude_user_id=user.id)

        revoke_sessions = (
            email != user.email
            or payload.role != user.role
            or (user.status and not new_status)
        )
        user.nama = payload.name
        user.email = email
        user.role = payload.role
        user.status = new_status
        if revoke_sessions:
            _revoke_active_sessions(db, user.id)

        db.flush()
        db.refresh(user)
    return user


def update_user_status(
    db: Session,
    user_id: int,
    payload: UserStatusUpdate,
    *,
    actor_id: int,
) -> User:
    with _user_write(db):
        user, active_admin_count = _lock_user_change_context(db, user_id)
        new_status = payload.status == UserStatus.ACTIVE
        _validate_admin_change(
            user,
            actor_id=actor_id,
            new_role=user.role,
            new_status=new_status,
            active_admin_count=active_admin_count,
        )
        if user.status and not new_status:
            _revoke_active_sessions(db, user.id)
        user.status = new_status
        db.flush()
        db.refresh(user)
    return user
