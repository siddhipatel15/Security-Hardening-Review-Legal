"""Redis-backed atomic distributed rate limiter and JWT JTI revocation store (LEX-006)."""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass

import redis
from redis.exceptions import RedisError

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Atomic fixed-window increment + TTL assignment to avoid race conditions.
_INCR_WITH_EXPIRE_LUA = """
local current = redis.call('INCR', KEYS[1])
if current == 1 then
  redis.call('EXPIRE', KEYS[1], tonumber(ARGV[1]))
end
local ttl = redis.call('TTL', KEYS[1])
if ttl < 0 then
  redis.call('EXPIRE', KEYS[1], tonumber(ARGV[1]))
  ttl = tonumber(ARGV[1])
end
return {current, ttl}
"""


def _hash_key(value: str) -> str:
    """Hash identifiers (email/IP) so Redis keys avoid storing raw PII."""
    return hashlib.sha256(value.strip().lower().encode("utf-8")).hexdigest()[:32]


@dataclass(frozen=True)
class RateLimitResult:
    """Outcome of a rate-limit evaluation."""

    allowed: bool
    retry_after_seconds: int = 0
    unavailable: bool = False


class RedisSecurityStore:
    """Provides fail-closed distributed login throttling, API limits, and JTI revocation."""

    def __init__(self, client: redis.Redis | None = None) -> None:
        self._client = client

    def _get_client(self) -> redis.Redis:
        if self._client is None:
            settings = get_settings()
            self._client = redis.Redis.from_url(
                settings.redis_url,
                socket_connect_timeout=2,
                socket_timeout=2,
                decode_responses=True,
            )
        return self._client

    def _atomic_incr(self, key: str, window_seconds: int) -> tuple[int, int]:
        client = self._get_client()
        result = client.eval(_INCR_WITH_EXPIRE_LUA, 1, key, window_seconds)
        return int(result[0]), max(1, int(result[1]))

    def check_login_allowed(self, *, client_ip: str, email: str) -> RateLimitResult:
        """Verify neither IP nor account is currently locked out (fail-closed by default)."""
        settings = get_settings()
        if not settings.rate_limit_enabled:
            return RateLimitResult(allowed=True)

        ip_key = f"lexshield:rl:login:ip:{_hash_key(client_ip)}"
        acct_key = f"lexshield:rl:login:acct:{_hash_key(email)}"
        try:
            client = self._get_client()
            ip_count = int(client.get(ip_key) or 0)
            acct_count = int(client.get(acct_key) or 0)

            if acct_count >= settings.login_max_attempts_per_account:
                ttl = max(1, int(client.ttl(acct_key) or settings.login_cooldown_seconds))
                return RateLimitResult(allowed=False, retry_after_seconds=ttl)

            if ip_count >= settings.login_max_attempts_per_ip:
                ttl = max(1, int(client.ttl(ip_key) or settings.login_cooldown_seconds))
                return RateLimitResult(allowed=False, retry_after_seconds=ttl)

            return RateLimitResult(allowed=True)
        except RedisError:
            logger.error(
                "Redis unavailable during login rate-limit check",
                extra={"operation": "login_rate_limit", "outcome": "error"},
            )
            if settings.rate_limit_failure_mode == "closed":
                return RateLimitResult(allowed=False, retry_after_seconds=30, unavailable=True)
            return RateLimitResult(allowed=True)

    def record_login_failure(self, *, client_ip: str, email: str) -> RateLimitResult:
        """Atomically record a failed login attempt against IP and account counters."""
        settings = get_settings()
        if not settings.rate_limit_enabled:
            return RateLimitResult(allowed=True)

        ip_key = f"lexshield:rl:login:ip:{_hash_key(client_ip)}"
        acct_key = f"lexshield:rl:login:acct:{_hash_key(email)}"
        try:
            acct_count, acct_ttl = self._atomic_incr(acct_key, settings.login_window_seconds)
            ip_count, ip_ttl = self._atomic_incr(ip_key, settings.login_window_seconds)
            if acct_count >= settings.login_max_attempts_per_account:
                self._get_client().expire(acct_key, settings.login_cooldown_seconds)
                return RateLimitResult(
                    allowed=False, retry_after_seconds=settings.login_cooldown_seconds
                )
            if ip_count >= settings.login_max_attempts_per_ip:
                self._get_client().expire(ip_key, settings.login_cooldown_seconds)
                return RateLimitResult(
                    allowed=False, retry_after_seconds=settings.login_cooldown_seconds
                )
            return RateLimitResult(allowed=True, retry_after_seconds=min(acct_ttl, ip_ttl))
        except RedisError:
            if settings.rate_limit_failure_mode == "closed":
                return RateLimitResult(allowed=False, retry_after_seconds=30, unavailable=True)
            return RateLimitResult(allowed=True)

    def reset_login_account_failures(self, *, email: str) -> None:
        """Clear per-account failure counter after successful login."""
        try:
            self._get_client().delete(f"lexshield:rl:login:acct:{_hash_key(email)}")
        except RedisError:
            logger.warning(
                "Unable to clear account failure counter after login",
                extra={"operation": "login_rate_limit_reset", "outcome": "error"},
            )

    def check_api_rate_limit(self, *, client_ip: str) -> RateLimitResult:
        """Enforce general per-minute API rate limit."""
        settings = get_settings()
        if not settings.rate_limit_enabled:
            return RateLimitResult(allowed=True)

        key = f"lexshield:rl:api:{_hash_key(client_ip)}"
        try:
            count, ttl = self._atomic_incr(key, 60)
            if count > settings.api_rate_limit_per_minute:
                return RateLimitResult(allowed=False, retry_after_seconds=ttl)
            return RateLimitResult(allowed=True)
        except RedisError:
            logger.error(
                "Redis unavailable during API rate-limit check",
                extra={"operation": "api_rate_limit", "outcome": "error"},
            )
            if settings.rate_limit_failure_mode == "closed":
                return RateLimitResult(allowed=False, retry_after_seconds=30, unavailable=True)
            return RateLimitResult(allowed=True)

    def revoke_token(self, *, jti: str, ttl_seconds: int) -> bool:
        """Store a revoked JWT identifier in Redis until its natural expiry."""
        try:
            safe_ttl = max(1, ttl_seconds)
            self._get_client().setex(f"lexshield:revoked_jti:{jti}", safe_ttl, "1")
            return True
        except RedisError:
            logger.error(
                "Redis unavailable while revoking JWT",
                extra={"operation": "jwt_revoke", "outcome": "error"},
            )
            return False

    def is_token_revoked(self, *, jti: str) -> bool:
        """Check whether a JWT jti has been revoked (fail-closed on Redis outage)."""
        settings = get_settings()
        try:
            return bool(self._get_client().exists(f"lexshield:revoked_jti:{jti}"))
        except RedisError as exc:
            logger.error(
                "Redis unavailable while checking JWT revocation",
                extra={"operation": "jwt_revocation_check", "outcome": "error"},
            )
            if settings.rate_limit_failure_mode == "closed":
                raise RuntimeError("Token revocation store unavailable") from exc
            return False
