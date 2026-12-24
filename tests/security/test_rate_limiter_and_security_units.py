"""Focused security unit tests covering rate limiter, JWT edge cases, and password policy."""

from __future__ import annotations

import uuid
from typing import Any

import jwt
import pytest
from tests.security.conftest import InMemoryRedisDouble

from app.core.config import get_settings
from app.security.jwt_handler import JWTValidationError, decode_access_token
from app.security.password_hashing import needs_rehash, validate_password_policy, verify_password
from app.security.permissions import Permission, role_has_permission
from app.security.rate_limiter import RedisSecurityStore
from app.security.redaction import sanitize_metadata


def test_api_rate_limit_and_redis_failure_modes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    monkeypatch.setenv("API_RATE_LIMIT_PER_MINUTE", "10")
    monkeypatch.setenv("RATE_LIMIT_FAILURE_MODE", "closed")
    get_settings.cache_clear()

    double = InMemoryRedisDouble()
    store = RedisSecurityStore(client=double)  # type: ignore[arg-type]

    for _ in range(10):
        assert store.check_api_rate_limit(client_ip="192.0.2.1").allowed is True
    blocked = store.check_api_rate_limit(client_ip="192.0.2.1")
    assert blocked.allowed is False
    assert blocked.retry_after_seconds > 0

    double.fail_next = True
    outage = store.check_api_rate_limit(client_ip="192.0.2.2")
    assert outage.allowed is False
    assert outage.unavailable is True

    # Account reset and token revoke handle Redis outages safely without crashing.
    double.fail_next = True
    store.reset_login_account_failures(email="user@example.invalid")
    double.fail_next = True
    assert store.revoke_token(jti="abc", ttl_seconds=60) is False
    get_settings.cache_clear()


def test_jwt_edge_cases_reject_disallowed_alg_type_and_bad_sub(
    security_env: dict[str, Any],
) -> None:
    settings = get_settings()
    with pytest.raises(JWTValidationError):
        decode_access_token("")

    wrong_alg = jwt.encode(
        {"sub": str(uuid.uuid4())},
        settings.jwt_secret_key,
        algorithm="HS512",
    )
    with pytest.raises(JWTValidationError):
        decode_access_token(wrong_alg)

    wrong_typ = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "role": "ADMIN",
            "jti": "j1",
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "iat": 1700000000,
            "exp": 9999999999,
            "typ": "refresh",
        },
        settings.jwt_secret_key,
        algorithm="HS256",
    )
    with pytest.raises(JWTValidationError):
        decode_access_token(wrong_typ)

    bad_sub = jwt.encode(
        {
            "sub": "not-a-uuid",
            "role": "ADMIN",
            "jti": "j2",
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "iat": 1700000000,
            "exp": 9999999999,
            "typ": "access",
        },
        settings.jwt_secret_key,
        algorithm="HS256",
    )
    with pytest.raises(JWTValidationError):
        decode_access_token(bad_sub)


def test_password_policy_unknown_role_and_metadata_redaction(
    security_env: dict[str, Any],
) -> None:
    with pytest.raises(ValueError):
        validate_password_policy("A" * 200)
    with pytest.raises(ValueError):
        validate_password_policy("alllowercaselettersonly")
    assert verify_password("", "somehash") is False
    assert needs_rehash("invalid-hash-format") is True

    assert role_has_permission("UNKNOWN_ROLE", Permission.INVENTORY_READ) is False
    assert sanitize_metadata(None) == {}
    nested = sanitize_metadata({"nested": {"secret": "hidden"}, "tags": ["token=xyz123", 42]})
    assert nested["nested"]["secret"] == "[REDACTED]"
    assert "[REDACTED]" in nested["tags"][0]
    assert nested["tags"][1] == 42
