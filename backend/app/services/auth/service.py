from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import hmac
from threading import Lock
import time
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    TokenExpiredError,
    TokenValidationError,
    decode_token,
    encode_token,
    hash_refresh_token,
    utc_timestamp,
    verify_dummy_password,
    verify_password,
)
from app.database.models.auth_session import AuthSession
from app.database.models.branch import Branch
from app.database.models.enums import UserRole
from app.database.models.user import User
from app.services.auth.schemas import LoginRequest


class InvalidCredentialsError(Exception):
    pass


class InvalidSessionError(Exception):
    pass


class LoginRateLimitError(Exception):
    def __init__(self, retry_after: int) -> None:
        super().__init__("Terlalu banyak percobaan login. Coba lagi nanti.")
        self.retry_after = retry_after


@dataclass(frozen=True)
class AuthResult:
    user: User
    access_token: str
    refresh_token: str
    session_expires_at: datetime


@dataclass(frozen=True)
class RefreshResult:
    access_token: str
    refresh_token: str
    session_expires_at: datetime


_attempts: dict[tuple[str, str], deque[float]] = defaultdict(deque)
_attempts_lock = Lock()


def _utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None, microsecond=0)


def _as_naive_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


def _attempt_keys(email: str, ip_address: str) -> tuple[tuple[str, str], ...]:
    return (("email", email), ("ip", ip_address))


def _trim_attempts(attempts: deque[float], now: float, window: int) -> None:
    while attempts and attempts[0] <= now - window:
        attempts.popleft()


def attempts_retry_after(
    keys: tuple[tuple[str, str], ...], *, maximum: int, window: int
) -> int | None:
    now = time.monotonic()
    with _attempts_lock:
        for key in keys:
            attempts = _attempts.get(key)
            if attempts is None:
                continue
            _trim_attempts(attempts, now, window)
            if len(attempts) >= maximum:
                return max(1, int(window - (now - attempts[0])) + 1)
    return None


def record_failed_attempt(keys: tuple[tuple[str, str], ...], *, window: int) -> None:
    now = time.monotonic()
    with _attempts_lock:
        for key in keys:
            attempts = _attempts[key]
            _trim_attempts(attempts, now, window)
            attempts.append(now)


def clear_attempts(keys: tuple[tuple[str, str], ...]) -> None:
    with _attempts_lock:
        for key in keys:
            _attempts.pop(key, None)


def generate_access_token(
    user_id: int,
    session_id: str,
    *,
    session_expires_at: datetime | None = None,
) -> str:
    settings = get_settings()
    issued_at = _utc_now()
    expires_at = issued_at + timedelta(minutes=settings.access_token_minutes)
    if session_expires_at is not None:
        expires_at = min(expires_at, _as_naive_utc(session_expires_at))
    return encode_token(
        {
            "sub": str(user_id),
            "sid": session_id,
            "jti": uuid4().hex,
            "token_type": "access",
            "iat": utc_timestamp(issued_at),
            "exp": utc_timestamp(expires_at),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
        },
        "access",
    )


def generate_refresh_token(
    user_id: int,
    session_id: str,
    *,
    expires_at: datetime,
) -> str:
    settings = get_settings()
    issued_at = _utc_now()
    return encode_token(
        {
            "sub": str(user_id),
            "sid": session_id,
            "jti": uuid4().hex,
            "token_type": "refresh",
            "iat": utc_timestamp(issued_at),
            "exp": utc_timestamp(_as_naive_utc(expires_at)),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
        },
        "refresh",
    )


def _lock_branch(db: Session, branch_id: int | None) -> Branch | None:
    if branch_id is None:
        return None
    return db.get(Branch, branch_id, with_for_update=True, populate_existing=True)


def _active_membership(user: User, branch: Branch | None) -> bool:
    if user.role == UserRole.ADMIN:
        return user.branch_id is None
    return branch is not None and branch.id == user.branch_id and branch.status


def login(db: Session, payload: LoginRequest, ip_address: str) -> AuthResult:
    settings = get_settings()
    email = str(payload.email).lower()
    keys = _attempt_keys(email, ip_address)
    retry_after = attempts_retry_after(
        keys, maximum=settings.login_max_attempts, window=settings.login_attempt_window_seconds
    )
    if retry_after is not None:
        raise LoginRateLimitError(retry_after)

    try:
        # Resolve the email before locking by primary key to avoid locking unrelated users.
        email_matches = func.lower(User.email) == email
        identity = db.execute(select(User.id, User.branch_id).where(email_matches)).one_or_none()
        user = None
        branch = None
        if identity is not None:
            user_id, branch_id = identity
            branch = _lock_branch(db, branch_id)
            user = db.scalar(
                select(User)
                .where(User.id == user_id, email_matches)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        password = payload.password.get_secret_value()
        if user is None:
            verify_dummy_password(password)
            password_valid = False
        else:
            password_valid = verify_password(password, user.password_hash)

        if user is None or not password_valid or not user.status or not _active_membership(user, branch):
            record_failed_attempt(keys, window=settings.login_attempt_window_seconds)
            raise InvalidCredentialsError("Email atau password tidak valid.")

        session_id = uuid4().hex
        session_expires_at = _utc_now() + timedelta(days=settings.refresh_token_days)
        refresh_token = generate_refresh_token(user.id, session_id, expires_at=session_expires_at)
        auth_session = AuthSession(
            user_id=user.id,
            session_id=session_id,
            refresh_token_hash=hash_refresh_token(refresh_token),
            expires_at=session_expires_at,
        )
        db.add(auth_session)
        db.commit()
    except Exception:
        db.rollback()
        raise

    clear_attempts(keys)
    return AuthResult(
        user=user,
        access_token=generate_access_token(
            user.id,
            session_id,
            session_expires_at=session_expires_at,
        ),
        refresh_token=refresh_token,
        session_expires_at=session_expires_at,
    )


def refresh(db: Session, refresh_token: str) -> RefreshResult:
    try:
        claims = decode_token(refresh_token, "refresh")
    except (TokenExpiredError, TokenValidationError) as exc:
        raise InvalidSessionError("Sesi autentikasi tidak valid.") from exc

    session_id = claims["sid"]
    user_id = int(claims["sub"])
    try:
        # Branch, user, then session. Membership changes use the same lock order.
        branch_id = db.scalar(select(User.branch_id).where(User.id == user_id))
        branch = _lock_branch(db, branch_id)
        user = db.get(User, user_id, with_for_update=True, populate_existing=True)
        auth_session = db.scalar(
            select(AuthSession)
            .where(AuthSession.session_id == session_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if auth_session is None or auth_session.user_id != user_id:
            raise InvalidSessionError("Sesi autentikasi tidak valid.")

        now = _utc_now()
        token_matches = hmac.compare_digest(
            auth_session.refresh_token_hash,
            hash_refresh_token(refresh_token),
        )
        if not token_matches:
            if auth_session.revoked_at is None:
                auth_session.revoked_at = now
            db.commit()
            raise InvalidSessionError("Sesi autentikasi tidak valid.")

        if (
            auth_session.revoked_at is not None
            or _as_naive_utc(auth_session.expires_at) <= now
        ):
            raise InvalidSessionError("Sesi autentikasi tidak valid.")

        if user is None or not user.status or not _active_membership(user, branch):
            auth_session.revoked_at = now
            db.commit()
            raise InvalidSessionError("Sesi autentikasi tidak valid.")

        session_expires_at = _as_naive_utc(auth_session.expires_at)
        new_refresh_token = generate_refresh_token(
            user_id,
            session_id,
            expires_at=session_expires_at,
        )
        auth_session.refresh_token_hash = hash_refresh_token(new_refresh_token)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return RefreshResult(
        access_token=generate_access_token(
            user_id,
            session_id,
            session_expires_at=session_expires_at,
        ),
        refresh_token=new_refresh_token,
        session_expires_at=session_expires_at,
    )


def logout(
    db: Session,
    access_token: str | None,
    refresh_token: str | None,
) -> None:
    claims: dict[str, object] | None = None
    using_refresh = False

    if access_token:
        try:
            claims = decode_token(access_token, "access")
        except TokenExpiredError:
            using_refresh = True
        except TokenValidationError:
            return
    else:
        using_refresh = True

    if using_refresh:
        if not refresh_token:
            return
        try:
            claims = decode_token(refresh_token, "refresh")
        except (TokenExpiredError, TokenValidationError):
            return

    if claims is None:
        return

    try:
        auth_session = db.scalar(
            select(AuthSession)
            .where(AuthSession.session_id == claims["sid"])
            .with_for_update()
        )
        if auth_session is None or auth_session.user_id != int(str(claims["sub"])):
            db.rollback()
            return
        if using_refresh and not hmac.compare_digest(
            auth_session.refresh_token_hash,
            hash_refresh_token(refresh_token or ""),
        ):
            db.rollback()
            return
        if auth_session.revoked_at is None:
            auth_session.revoked_at = _utc_now()
            db.commit()
        else:
            db.rollback()
    except Exception:
        db.rollback()
        raise
