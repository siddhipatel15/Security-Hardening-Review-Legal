"""FastAPI application factory and hardened ASGI entrypoint (LexShield)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.api.v1 import health
from app.core.config import get_settings
from app.core.error_handlers import register_exception_handlers
from app.core.logging import configure_logging
from app.i18n.translator import translator
from app.middleware.language import LanguageMiddleware
from app.middleware.request_id import RequestIDMiddleware
from app.middleware.security_headers import SecurityHeadersMiddleware
from app.monitoring.metrics import PrometheusMiddleware

OPENAPI_TAGS = [
    {"name": "Authentication", "description": "JWT authentication, logout/revocation, profile."},
    {"name": "Users", "description": "Admin-only employee account and RBAC management."},
    {"name": "Audit Logs", "description": "Admin-only sanitized security audit log queries."},
    {"name": "Inventory", "description": "Manage legal office inventory SKUs and stock levels."},
    {"name": "Orders", "description": "Create and query owner-bound employee inventory orders."},
    {
        "name": "Reservations",
        "description": (
            "Concurrency-safe reservation lifecycle with owner-scoped idempotency: "
            "ACTIVE -> CONFIRMED, ACTIVE -> CANCELLED, ACTIVE -> EXPIRED."
        ),
    },
    {"name": "Health", "description": "Liveness and dependency readiness probes."},
]


def create_app() -> FastAPI:
    """Create and configure the hardened FastAPI application instance."""
    settings = get_settings()
    configure_logging(settings.log_level)

    docs_url = "/docs" if settings.docs_enabled else None
    redoc_url = "/redoc" if settings.docs_enabled else None
    openapi_url = "/openapi.json" if settings.docs_enabled else None

    application = FastAPI(
        title=f"{settings.app_name} — Legal Security Hardened API",
        version=settings.app_version,
        description=translator.translate("api.description", language=settings.default_language),
        openapi_tags=OPENAPI_TAGS,
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
        debug=settings.app_debug,
    )

    # Middleware runs innermost-to-outermost on response:
    # RequestID -> Prometheus -> SecurityHeaders -> Language -> CORS -> Router
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins_list,
        allow_credentials=settings.cors_allow_credentials,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Accept-Language",
            "Idempotency-Key",
            "X-Request-ID",
        ],
        expose_headers=["X-Request-ID", "Content-Language", "Retry-After"],
    )
    application.add_middleware(LanguageMiddleware)
    application.add_middleware(SecurityHeadersMiddleware)
    application.add_middleware(PrometheusMiddleware)
    application.add_middleware(RequestIDMiddleware)

    register_exception_handlers(application)

    application.include_router(health.router)
    application.include_router(api_router)

    return application


app = create_app()
