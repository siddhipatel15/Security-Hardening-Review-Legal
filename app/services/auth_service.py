"""Authentication service using Argon2id, PyJWT, and Redis rate limiting."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from functools import lru_cache

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    InvalidCredentials,
    RateLimitExceeded,
    ServiceUnavailable,
)
from app.models.user import User
from app.monitoring.metrics import AUTH_EVENTS_TOTAL, RATE_LIMIT_REJECTIONS_TOTAL
from app.repositories.user_repository import UserRepository
from app.security.jwt_handler import TokenPayload, create_access_token
from app.security.password_hashing import hash_password, needs_rehash, verify_password
from app.security.rate_limiter import RedisSecurityStore
from app.services.audit_service import AuditService


@lru_cache(maxsize=1)
def _get_dummy_hash() -> str:
    """Lazily compute dummy Argon2id hash to equalize timing without import-time env coupling."""
    return hash_password("LexShield#DummyTimingEqualizer!2026")


class AuthService:
    """Coordinates login throttling, Argon2id verification, JWT issuance, and revocation."""

    def __init__(self, db: Session, security_store: RedisSecurityStore) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.audit = AuditService(db)
        self.security_store = security_store

    async def authenticate(
        self,
        *,
        email: str,
        password: str,
        client_ip: str,
    ) -> tuple[str, TokenPayload, User]:
        """Authenticate a user safely with event-loop offloading and fail-closed throttling."""
        normalized_email = email.strip().lower()
        limit_check = self.security_store.check_login_allowed(
            client_ip=client_ip,
            email=normalized_email,
        )
        if limit_check.unavailable:
            AUTH_EVENTS_TOTAL.labels(outcome="store_unavailable").inc()
            raise ServiceUnavailable()
        if not limit_check.allowed:
            RATE_LIMIT_REJECTIONS_TOTAL.labels(scope="login").inc()
            AUTH_EVENTS_TOTAL.labels(outcome="rate_limited").inc()
            self.audit.record(
                action="auth.login",
                resource_type="auth",
                outcome="rate_limited",
                metadata={"retry_after_seconds": limit_check.retry_after_seconds},
            )
            raise RateLimitExceeded(
                details={"retry_after_seconds": limit_check.retry_after_seconds}
            )

        user = self.users.get_by_email(normalized_email)
        target_hash = user.password_hash if user is not None else _get_dummy_hash()

        # Offload CPU- and memory-intensive Argon2id verification off the async event loop.
        password_ok = await asyncio.to_thread(verify_password, password, target_hash)

        if user is None or not user.is_active or not password_ok:
            failure_result = self.security_store.record_login_failure(
                client_ip=client_ip,
                email=normalized_email,
            )
            if failure_result.unavailable:
                raise ServiceUnavailable()
            AUTH_EVENTS_TOTAL.labels(outcome="failed").inc()
            self.audit.record(
                action="auth.login",
                resource_type="auth",
                outcome="failed",
                actor_id=user.id if user is not None else None,
                actor_role=user.role if user is not None else None,
                metadata={"reason": "invalid_credentials_or_inactive"},
            )
            if not failure_result.allowed:
                RATE_LIMIT_REJECTIONS_TOTAL.labels(scope="login").inc()
                raise RateLimitExceeded(
                    details={"retry_after_seconds": failure_result.retry_after_seconds}
                )
            raise InvalidCredentials()

        if needs_rehash(user.password_hash):
            user.password_hash = await asyncio.to_thread(hash_password, password)
            self.db.commit()

        self.security_store.reset_login_account_failures(email=normalized_email)
        token, payload = create_access_token(user_id=user.id, role=user.role)
        AUTH_EVENTS_TOTAL.labels(outcome="succeeded").inc()
        self.audit.record(
            action="auth.login",
            resource_type="auth",
            outcome="succeeded",
            actor_id=user.id,
            actor_role=user.role,
            resource_id=str(user.id),
        )
        return token, payload, user

    def logout(self, *, token_payload: TokenPayload, user: User) -> bool:
        """Revoke the current JWT jti until its expiration timestamp."""
        now = datetime.now(UTC)
        ttl = int((token_payload.expires_at - now).total_seconds())
        revoked = self.security_store.revoke_token(jti=token_payload.jti, ttl_seconds=max(1, ttl))
        if not revoked and get_settings().rate_limit_failure_mode == "closed":
            raise ServiceUnavailable()
        self.audit.record(
            action="auth.logout",
            resource_type="auth",
            outcome="succeeded",
            actor_id=user.id,
            actor_role=user.role,
            resource_id=str(user.id),
        )
        return revoked
