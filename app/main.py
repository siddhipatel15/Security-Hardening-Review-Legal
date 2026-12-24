"""FastAPI application factory and ASGI entrypoint."""

from __future__ import annotations

from fastapi import FastAPI

from app.api.router import api_router
from app.api.v1 import health
from app.core.config import get_settings
from app.core.error_handlers import register_exception_handlers
from app.core.logging import configure_logging
from app.i18n.translator import translator
from app.middleware.language import LanguageMiddleware
from app.middleware.request_id import RequestIDMiddleware

OPENAPI_TAGS = [
    {"name": "Inventory", "description": "Manage legal office inventory SKUs and stock levels."},
    {"name": "Orders", "description": "Create and query employee inventory orders."},
    {
        "name": "Reservations",
        "description": (
            "Concurrency-safe reservation lifecycle: "
            "ACTIVE -> CONFIRMED, ACTIVE -> CANCELLED, ACTIVE -> EXPIRED."
        ),
    },
    {"name": "Health", "description": "Liveness and dependency readiness probes."},
]


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    configure_logging(settings.log_level)

    application = FastAPI(
        title=f"{settings.app_name} — Legal",
        version=settings.app_version,
        description=translator.translate("api.description", language=settings.default_language),
        openapi_tags=OPENAPI_TAGS,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # Order matters: RequestID runs outermost so logs inside LanguageMiddleware carry request_id.
    application.add_middleware(LanguageMiddleware)
    application.add_middleware(RequestIDMiddleware)

    register_exception_handlers(application)

    application.include_router(health.router)
    application.include_router(api_router)

    return application


app = create_app()
