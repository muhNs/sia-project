"""Aturan bisnis dan transaksi database untuk manajemen pengguna."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
import logging

from fastapi import HTTPException
from sqlalchemy import ColumnElement, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password, verify_password
from app.database.models.auth_session import AuthSession
from app.database.models.ai_agent_thread import AIAgentThread
from app.database.models.branch import Branch
from app.database.models.enums import JournalStatus, JournalType, UserRole
from app.database.models.journal import Journal
from app.database.models.user import User
from app.services.auth.service import attempts_retry_after, clear_attempts, record_failed_attempt
from app.services.users.schemas import (
    UserCreate,
    UserListQuery,
    UserPasswordReset,
    UserStatus,
    UserStatusUpdate,
    UserUpdate,
)

logger = logging.getLogger(f"uvicorn.error.{__name__}")


class UserNotFoundError(Exception):
    pass


class UserConflictError(Exception):
    pass


class PasswordResetForbiddenError(Exception):
    pass


class PasswordResetRateLimitError(Exception):
    def __init__(self, retry_after: int) -> None:
        super().__init__("Terlalu banyak percobaan verifikasi. Coba lagi nanti.")
        self.retry_after = retry_after


class PasswordResetUnchangedError(Exception):
    pass


class PasswordResetStorageError(Exception):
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


def audit_user_event(
    event: str, *, actor_id: int | None, target_id: int | None, outcome: str
) -> None:
    timestamp = datetime.now(UTC).isoformat()
    logger.log(
        logging.INFO if outcome == "success" else logging.WARNING,
        "%s actor_id=%s target_id=%s timestamp=%s outcome=%s",
        event, actor_id, target_id, timestamp, outcome,
        extra={"event": event, "actor_id": actor_id, "target_id": target_id,
               "timestamp": timestamp, "outcome": outcome},
    )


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
    if query.branch_id is not None:
        conditions.append(User.branch_id == query.branch_id)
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


def _validate_admin_change(
    user: User,
    *,
    actor_id: int,
    new_role: UserRole,
    new_status: bool,
    new_email: str,
) -> None:
    if new_role != user.role:
        audit_user_event(
            "user.privilege_denied", actor_id=actor_id, target_id=user.id, outcome="role_change"
        )
        raise UserConflictError("Role pengguna tidak dapat diubah.")
    if user.role == UserRole.ADMIN and (not new_status or new_email != user.email.lower()):
        audit_user_event(
            "user.privilege_denied", actor_id=actor_id, target_id=user.id, outcome="admin_change"
        )
        raise UserConflictError(
            "Status ADMIN harus aktif dan email ADMIN tidak dapat diubah melalui manajemen pengguna."
        )


def _revoke_active_sessions(db: Session, user_id: int) -> None:
    db.execute(
        update(AuthSession)
        .where(
            AuthSession.user_id == user_id,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=_utc_now())
    )


def _lock_target_branch(db: Session, target: int | None, current: int | None = None) -> Branch:
    if target is None:
        raise HTTPException(422, "branchId wajib diisi untuk ACCOUNTANT.")
    branch_ids = sorted({branch_id for branch_id in (current, target) if branch_id is not None})
    branches = db.scalars(
        select(Branch).where(Branch.id.in_(branch_ids)).order_by(Branch.id)
        .with_for_update().execution_options(populate_existing=True)
    ).all()
    branch = next((branch for branch in branches if branch.id == target), None)
    if branch is None or not branch.status:
        raise UserConflictError("Cabang tujuan tidak tersedia atau nonaktif.")
    return branch


def _ensure_reassignment_available(db: Session, user: User) -> None:
    draft = db.scalar(select(Journal.id).where(
        Journal.branch_id == user.branch_id, Journal.created_by == user.id,
        Journal.jenis_jurnal == JournalType.GENERAL, Journal.status == JournalStatus.DRAFT,
    ).limit(1).with_for_update())
    pending_thread = db.scalar(select(AIAgentThread.id).where(
        AIAgentThread.branch_id == user.branch_id, AIAgentThread.user_id == user.id,
        AIAgentThread.status.notin_(("DRAFT_SAVED", "CANCELLED")),
    ).limit(1).with_for_update())
    if draft is not None or pending_thread is not None:
        raise UserConflictError("Selesaikan jurnal draft dan thread AI aktif sebelum mengganti cabang.")


def create_user(db: Session, payload: UserCreate, *, actor_id: int) -> User:
    if payload.role != UserRole.ACCOUNTANT:
        audit_user_event("user.privilege_denied", actor_id=actor_id, target_id=None, outcome="admin_create")
        raise UserConflictError("Hanya akun ACCOUNTANT yang dapat dibuat melalui manajemen pengguna.")
    email = str(payload.email).lower()
    with _user_write(db):
        branch = _lock_target_branch(db, payload.branch_id)
        user = User(
            nama=payload.name, email=email, branch_id=branch.id,
            password_hash=hash_password(payload.password.get_secret_value()),
            role=payload.role, status=True,
        )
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
        snapshot = get_user_by_id(db, user_id)
        previous_branch = snapshot.branch_id
        if snapshot.role == UserRole.ACCOUNTANT and payload.role == UserRole.ACCOUNTANT:
            _lock_target_branch(db, payload.branch_id, previous_branch)
        user = get_user_by_id(db, user_id, for_update=True)
        if user.branch_id != previous_branch:
            raise UserConflictError("Penugasan cabang berubah. Ulangi perubahan.")
        email = str(payload.email).lower()
        new_status = payload.status == UserStatus.ACTIVE
        _validate_admin_change(
            user,
            actor_id=actor_id,
            new_role=payload.role,
            new_status=new_status,
            new_email=email,
        )
        _ensure_email_available(db, email, exclude_user_id=user.id)
        if user.role == UserRole.ADMIN and payload.branch_id is not None:
            raise UserConflictError("ADMIN tidak dapat ditugaskan ke cabang.")
        reassigned = user.branch_id != payload.branch_id
        if reassigned:
            _ensure_reassignment_available(db, user)
            user.branch_id = payload.branch_id

        revoke_sessions = (
            (user.role != UserRole.ADMIN and email != user.email)
            or (user.status and not new_status)
            or reassigned
        )
        user.nama = payload.name
        if user.role != UserRole.ADMIN:
            user.email = email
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
        user = get_user_by_id(db, user_id, for_update=True)
        new_status = payload.status == UserStatus.ACTIVE
        _validate_admin_change(
            user,
            actor_id=actor_id,
            new_role=user.role,
            new_status=new_status,
            new_email=user.email.lower(),
        )
        if user.status and not new_status:
            _revoke_active_sessions(db, user.id)
        user.status = new_status
        db.flush()
        db.refresh(user)
    return user


def reset_password(
    db: Session, user_id: int, payload: UserPasswordReset, *, actor_id: int
) -> None:
    settings = get_settings()
    keys = (("password_reset", str(actor_id)),)
    outcome = "storage_failed"
    try:
        with _user_write(db):
            # Serialise attempts per admin and always load the current credentials.
            actor = db.get(User, actor_id, with_for_update=True, populate_existing=True)
            if actor is None or actor.role != UserRole.ADMIN or not actor.status:
                outcome = "forbidden"
                raise PasswordResetForbiddenError("Verifikasi administrator gagal.")
            window = settings.password_reset_attempt_window_seconds
            retry_after = attempts_retry_after(
                keys, maximum=settings.password_reset_max_attempts, window=window
            )
            if retry_after is not None:
                outcome = "rate_limited"
                raise PasswordResetRateLimitError(retry_after)
            if not verify_password(payload.admin_password.get_secret_value(), actor.password_hash):
                record_failed_attempt(keys, window=window)
                outcome = "verification_failed"
                raise PasswordResetForbiddenError("Verifikasi administrator gagal.")
            clear_attempts(keys)

            outcome = "target_not_found"
            target = get_user_by_id(db, user_id, for_update=True)
            if target.role != UserRole.ACCOUNTANT or target.id == actor_id:
                outcome = "target_forbidden"
                raise UserConflictError("Reset password hanya tersedia untuk akun ACCOUNTANT.")
            new_password = payload.new_password.get_secret_value()
            if verify_password(new_password, target.password_hash):
                outcome = "password_unchanged"
                raise PasswordResetUnchangedError("Password baru harus berbeda dari password lama.")

            outcome = "storage_failed"
            target.password_hash = hash_password(new_password)
            db.flush()
            _revoke_active_sessions(db, target.id)
    except (
        PasswordResetForbiddenError, PasswordResetRateLimitError, PasswordResetUnchangedError,
        UserNotFoundError, UserConflictError,
    ):
        raise
    except Exception:
        outcome = "storage_failed"
        raise PasswordResetStorageError("Reset password gagal disimpan.") from None
    else:
        outcome = "success"
    finally:
        audit_user_event("user.password_reset", actor_id=actor_id, target_id=user_id, outcome=outcome)
