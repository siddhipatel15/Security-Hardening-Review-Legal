"""Shared FastAPI dependency providers including auth, RBAC, and audit (LEX-001, LEX-002)."""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import AuthenticationRequired, PermissionDenied, ServiceUnavailable
from app.models.user import User
from app.monitoring.metrics import AUTH_EVENTS_TOTAL, AUTHZ_DENIALS_TOTAL
from app.repositories.user_repository import UserRepository
from app.security.jwt_handler import JWTValidationError, TokenPayload, decode_access_token
from app.security.permissions import Permission, role_has_permission
from app.security.rate_limiter import RedisSecurityStore
from app.services.audit_service import AuditService
from app.services.auth_service import AuthService
from app.services.inventory_service import InventoryService
from app.services.order_service import OrderService
from app.services.reservation_service import ReservationService
from app.services.user_service import UserService


@lru_cache(maxsize=1)
def get_security_store() -> RedisSecurityStore:
    """Return shared RedisSecurityStore (overridable in FastAPI tests)."""
    return RedisSecurityStore()


def get_language(request: Request) -> str:
    """Return the negotiated response language attached by middleware."""
    return getattr(request.state, "language", get_settings().default_language)


def get_client_ip(request: Request, settings: Settings = Depends(get_settings)) -> str:
    """Resolve client IP trusting X-Forwarded-For only from configured proxy IPs."""
    peer_ip = request.client.host if request.client else "unknown"
    if settings.trust_proxy_headers and peer_ip in settings.trusted_proxy_ips_set:
        real_ip = request.headers.get("X-Real-IP")
        if real_ip and real_ip.strip():
            return real_ip.strip()
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            first_hop = forwarded.split(",")[0].strip()
            if first_hop:
                return first_hop
    return peer_ip


def get_inventory_service(db: Session = Depends(get_db)) -> InventoryService:
    return InventoryService(db)


def get_order_service(db: Session = Depends(get_db)) -> OrderService:
    return OrderService(db)


def get_reservation_service(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReservationService:
    return ReservationService(
        db=db,
        ttl_seconds=settings.reservation_ttl_seconds,
        max_retries=settings.max_lock_retries,
        retry_base_delay_seconds=settings.retry_base_delay_seconds,
    )


def get_audit_service(db: Session = Depends(get_db)) -> AuditService:
    return AuditService(db)


def get_user_service(db: Session = Depends(get_db)) -> UserService:
    return UserService(db)


def get_auth_service(
    db: Session = Depends(get_db),
    security_store: RedisSecurityStore = Depends(get_security_store),
) -> AuthService:
    return AuthService(db=db, security_store=security_store)


def get_current_token_and_user(
    authorization: str | None = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
    security_store: RedisSecurityStore = Depends(get_security_store),
) -> tuple[TokenPayload, User]:
    """Verify Bearer JWT, check revocation store, and load active user from DB."""
    if not authorization or not authorization.startswith("Bearer "):
        AUTH_EVENTS_TOTAL.labels(outcome="missing_token").inc()
        raise AuthenticationRequired()

    raw_token = authorization.removeprefix("Bearer ").strip()
    try:
        token_payload = decode_access_token(raw_token)
    except JWTValidationError as exc:
        AUTH_EVENTS_TOTAL.labels(outcome="invalid_token").inc()
        raise AuthenticationRequired() from exc

    try:
        if security_store.is_token_revoked(jti=token_payload.jti):
            AUTH_EVENTS_TOTAL.labels(outcome="revoked_token").inc()
            raise AuthenticationRequired()
    except RuntimeError as exc:
        raise ServiceUnavailable() from exc

    user = UserRepository(db).get_by_id(token_payload.subject)
    if user is None or not user.is_active:
        AUTH_EVENTS_TOTAL.labels(outcome="inactive_or_missing_user").inc()
        raise AuthenticationRequired()

    return token_payload, user


def get_current_user(
    token_and_user: tuple[TokenPayload, User] = Depends(get_current_token_and_user),
) -> User:
    """Return the authenticated active User record."""
    return token_and_user[1]


def require_permission(permission: Permission, *, resource_type: str = "api") -> Callable:
    """Create a FastAPI dependency enforcing server-side deny-by-default RBAC."""

    def _dependency(
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if not role_has_permission(user.role, permission):
            AUTHZ_DENIALS_TOTAL.labels(resource_type=resource_type).inc()
            AuditService(db).record(
                action=f"authz.denied.{permission.value}",
                resource_type=resource_type,
                outcome="denied",
                actor_id=user.id,
                actor_role=user.role,
            )
            raise PermissionDenied(details={"required_permission": permission.value})
        return user

    return _dependency
