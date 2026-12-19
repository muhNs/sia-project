from datetime import UTC, datetime
from hashlib import sha256
from typing import Any, Literal

import jwt
from jwt import ExpiredSignatureError, InvalidTokenError
from pwdlib import PasswordHash

from app.core.config import get_settings

ACCESS_COOKIE_NAME = "access_token"
REFRESH_COOKIE_NAME = "refresh_token"
ACCESS_COOKIE_PATH = "/api/v1"
REFRESH_COOKIE_PATH = "/api/v1/auth"

NEW_PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128
_COMMON_PASSWORDS = frozenset({
    "123456789012345",
    "1234567890123456",
    "12345678901234567890",
    "adminadminadmin",
    "administrator123",
    "adminpassword123",
    "iloveyou1234567",
    "letmeinletmein123",
    "password12345678",
    "password123456789!",
    "passwordpassword",
    "passwordpassword123",
    "qwerty1234567890",
    "qwertyuiopasdfgh",
    "qwertyuiopqwerty",
})

TokenType = Literal["access", "refresh"]
_password_hash = PasswordHash.recommended()
_dummy_password_hash = _password_hash.hash("not-a-real-password")


class TokenValidationError(Exception):
    pass


class TokenExpiredError(TokenValidationError):
    pass


def validate_new_password(password: str) -> None:
    if not NEW_PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH:
        raise ValueError(
            f"Password baru harus sepanjang {NEW_PASSWORD_MIN_LENGTH}-{PASSWORD_MAX_LENGTH} karakter."
        )
    candidate = password.strip().casefold()
    if len(set(candidate)) < 2 or candidate in _COMMON_PASSWORDS:
        raise ValueError("Password baru terlalu mudah ditebak.")
    try:
        password.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("Password baru mengandung karakter Unicode yang tidak valid.") from None


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hash.verify(password, password_hash)
    except Exception:
        return False


def verify_dummy_password(password: str) -> None:
    verify_password(password, _dummy_password_hash)


def hash_refresh_token(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()


def encode_token(claims: dict[str, Any], token_type: TokenType) -> str:
    settings = get_settings()
    secret = (
        settings.jwt_access_secret
        if token_type == "access"
        else settings.jwt_refresh_secret
    )
    return jwt.encode(
        claims,
        secret.get_secret_value(),
        algorithm="HS256",
    )


def decode_token(token: str, expected_type: TokenType) -> dict[str, Any]:
    settings = get_settings()
    secret = (
        settings.jwt_access_secret
        if expected_type == "access"
        else settings.jwt_refresh_secret
    )
    try:
        claims = jwt.decode(
            token,
            secret.get_secret_value(),
            algorithms=["HS256"],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
            options={
                "require": [
                    "sub",
                    "sid",
                    "jti",
                    "token_type",
                    "iat",
                    "exp",
                    "iss",
                    "aud",
                ],
                "verify_iat": True,
                "verify_exp": True,
            },
        )
    except ExpiredSignatureError as exc:
        raise TokenExpiredError("Token kedaluwarsa.") from exc
    except InvalidTokenError as exc:
        raise TokenValidationError("Token tidak valid.") from exc

    sub = claims.get("sub")
    sid = claims.get("sid")
    jti = claims.get("jti")
    iat = claims.get("iat")
    exp = claims.get("exp")
    if (
        not isinstance(sub, str)
        or not sub.isdecimal()
        or int(sub) < 1
        or not isinstance(sid, str)
        or not 1 <= len(sid) <= 64
        or not isinstance(jti, str)
        or not 1 <= len(jti) <= 64
        or isinstance(iat, bool)
        or not isinstance(iat, int)
        or isinstance(exp, bool)
        or not isinstance(exp, int)
        or exp <= iat
        or claims.get("token_type") != expected_type
        or claims.get("iss") != settings.jwt_issuer
        or claims.get("aud") != settings.jwt_audience
    ):
        raise TokenValidationError("Klaim token tidak valid.")

    return claims


def utc_timestamp(value: datetime) -> int:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return int(value.timestamp())
