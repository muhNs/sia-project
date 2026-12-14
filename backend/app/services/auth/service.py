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


def _check_login_limit(email: str, ip_address: str) -> None:
    settings = get_settings()
    now = time.monotonic()
    with _attempts_lock:
        for key in _attempt_keys(email, ip_address):
            attempts = _attempts[key]
            _trim_attempts(attempts, now, settings.login_attempt_window_seconds)
            if len(attempts) >= settings.login_max_attempts:
                retry_after = max(
                    1,
                    int(
                        settings.login_attempt_window_seconds
                        - (now - attempts[0])
                    )
                    + 1,
                )
                raise LoginRateLimitError(retry_after)


def _record_login_failure(email: str, ip_address: str) -> None:
    settings = get_settings()
    now = time.monotonic()
    with _attempts_lock:
        for key in _attempt_keys(email, ip_address):
            attempts = _attempts[key]
            _trim_attempts(attempts, now, settings.login_attempt_window_seconds)
            attempts.append(now)


def _clear_login_attempts(email: str, ip_address: str) -> None:
    with _attempts_lock:
        for key in _attempt_keys(email, ip_address):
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


def login(db: Session, payload: LoginRequest, ip_address: str) -> AuthResult:
    settings = get_settings()
    email = str(payload.email).lower()
    _check_login_limit(email, ip_address)

    user = db.scalar(select(User).where(func.lower(User.email) == email))
    password = payload.password.get_secret_value()
    if user is None:
        verify_dummy_password(password)
        password_valid = False
    else:
        password_valid = verify_password(password, user.password_hash)

    if user is None or not password_valid or not user.status:
        _record_login_failure(email, ip_address)
        raise InvalidCredentialsError("Email atau password tidak valid.")

    session_id = uuid4().hex
    session_expires_at = _utc_now() + timedelta(days=settings.refresh_token_days)
    refresh_token = generate_refresh_token(
        user.id,
        session_id,
        expires_at=session_expires_at,
    )
    auth_session = AuthSession(
        user_id=user.id,
        session_id=session_id,
        refresh_token_hash=hash_refresh_token(refresh_token),
        expires_at=session_expires_at,
        revoked_at=None,
    )

    try:
        db.add(auth_session)
        db.commit()
    except Exception:
        db.rollback()
        raise

    _clear_login_attempts(email, ip_address)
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
    now = _utc_now()

    try:
        auth_session = db.scalar(
            select(AuthSession)
            .where(AuthSession.session_id == session_id)
            .with_for_update()
        )
        if auth_session is None:
            raise InvalidSessionError("Sesi autentikasi tidak valid.")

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
            auth_session.user_id != user_id
            or auth_session.revoked_at is not None
            or _as_naive_utc(auth_session.expires_at) <= now
        ):
            raise InvalidSessionError("Sesi autentikasi tidak valid.")

        user = db.get(User, user_id)
        if user is None or not user.status:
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
    except InvalidSessionError:
        db.rollback()
        raise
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
