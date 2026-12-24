"""JWT token issuance, strict verification, and revocation helpers (LEX-001, LEX-005)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from jwt import InvalidTokenError

from app.core.config import get_settings


@dataclass(frozen=True)
class TokenPayload:
    """Validated JWT access-token claims."""

    subject: uuid.UUID
    role: str
    jti: str
    expires_at: datetime
    issued_at: datetime


class JWTValidationError(Exception):
    """Raised when a bearer token is missing, malformed, expired, or untrusted."""


def create_access_token(
    *,
    user_id: uuid.UUID,
    role: str,
    now: datetime | None = None,
    expires_delta: timedelta | None = None,
) -> tuple[str, TokenPayload]:
    """Sign a short-lived JWT access token with explicit iss, aud, exp, iat, and jti."""
    settings = get_settings()
    issued_at = now.astimezone(UTC) if now else datetime.now(UTC)
    delta = expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    expires_at = issued_at + delta
    jti = str(uuid.uuid4())

    claims: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "jti": jti,
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": int(issued_at.timestamp()),
        "nbf": int(issued_at.timestamp()),
        "exp": int(expires_at.timestamp()),
        "typ": "access",
    }

    encoded = jwt.encode(claims, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return encoded, TokenPayload(
        subject=user_id,
        role=role,
        jti=jti,
        expires_at=expires_at,
        issued_at=issued_at,
    )


def decode_access_token(token: str) -> TokenPayload:
    """Verify signature, algorithm allowlist, issuer, audience, and required claims."""
    if not token or len(token) > 4096:
        raise JWTValidationError("Invalid token length")

    settings = get_settings()
    try:
        header = jwt.get_unverified_header(token)
        alg = str(header.get("alg", "")).upper()
        if alg != settings.jwt_algorithm.upper():
            raise JWTValidationError("Disallowed token algorithm")

        raw = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={"require": ["sub", "role", "jti", "exp", "iat", "iss", "aud", "typ"]},
        )
    except InvalidTokenError as exc:
        raise JWTValidationError("Token verification failed") from exc

    if raw.get("typ") != "access":
        raise JWTValidationError("Invalid token type")

    try:
        subject = uuid.UUID(str(raw["sub"]))
        exp_dt = datetime.fromtimestamp(int(raw["exp"]), tz=UTC)
        iat_dt = datetime.fromtimestamp(int(raw["iat"]), tz=UTC)
    except (ValueError, TypeError) as exc:
        raise JWTValidationError("Malformed token claims") from exc

    jti = str(raw["jti"]).strip()
    role = str(raw["role"]).strip().upper()
    if not jti or not role:
        raise JWTValidationError("Missing required claim values")

    return TokenPayload(
        subject=subject,
        role=role,
        jti=jti,
        expires_at=exp_dt,
        issued_at=iat_dt,
    )
