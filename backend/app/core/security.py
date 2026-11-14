import hashlib
import re
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings
from app.core.exceptions import DomainError

hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4)
_dummy_hash = hasher.hash(secrets.token_urlsafe(32))


def now():
    return datetime.now(UTC)


def digest_token(value: str):
    return hashlib.sha256(value.encode()).hexdigest()


def new_secret():
    return secrets.token_urlsafe(48)


def verify_password(encoded: str | None, value: str):
    try:
        return hasher.verify(encoded or _dummy_hash, value) and encoded is not None
    except (VerificationError, InvalidHashError):
        return False


def validate_password(value: str):
    if not (12 <= len(value) <= 128) or not all(
        re.search(pattern, value) for pattern in [r"[a-z]", r"[A-Z]", r"\d", r"[^a-zA-Z0-9\s]"]
    ):
        raise ValueError("Mật khẩu dài 12–128 ký tự, có chữ hoa, chữ thường, số và ký tự đặc biệt")
    return value


def create_access_token(user_id: UUID, session_id: UUID, authz_version: int):
    settings = get_settings()
    issued = now()
    return jwt.encode(
        {
            "sub": str(user_id),
            "sid": str(session_id),
            "jti": str(uuid4()),
            "iat": issued,
            "exp": issued + timedelta(minutes=settings.access_token_minutes),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "authz_version": authz_version,
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )


def decode_access_token(value: str):
    settings = get_settings()
    try:
        payload = jwt.decode(
            value,
            settings.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={"require": ["sub", "sid", "jti", "iat", "exp", "iss", "aud", "authz_version"]},
        )
        for field in ["sub", "sid", "jti"]:
            payload[field] = UUID(payload[field])
        if type(payload["authz_version"]) is not int or payload["authz_version"] < 1:
            raise ValueError("Invalid authorization version")
        return payload
    except (jwt.PyJWTError, ValueError, TypeError, AttributeError) as exc:
        raise DomainError(401, "INVALID_TOKEN", "Phiên đăng nhập không hợp lệ") from exc
