"""Centralized FastAPI exception handlers returning localized redacted JSON envelopes."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import AppException
from app.core.logging import get_logger
from app.i18n.translator import translator
from app.monitoring.metrics import UNEXPECTED_ERRORS_TOTAL

logger = get_logger(__name__)


def _request_language(request: Request) -> str:
    return getattr(request.state, "language", translator.default_language)


def _error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    language: str,
    details: dict[str, Any] | None = None,
    extra_headers: dict[str, str] | None = None,
) -> JSONResponse:
    headers = {"Content-Language": language}
    if extra_headers:
        headers.update(extra_headers)
    return JSONResponse(
        status_code=status_code,
        content={
            "success": False,
            "code": code,
            "message": message,
            "details": details or {},
        },
        headers=headers,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach localized exception handlers to the FastAPI application."""

    @app.exception_handler(AppException)
    async def handle_app_exception(request: Request, exc: AppException) -> JSONResponse:
        lang = _request_language(request)
        message = translator.translate(exc.message_key, language=lang, params=exc.params)
        extra_headers: dict[str, str] = {}
        if exc.status_code == 429 and "retry_after_seconds" in exc.details:
            extra_headers["Retry-After"] = str(exc.details["retry_after_seconds"])
        if exc.status_code == 401:
            extra_headers["WWW-Authenticate"] = "Bearer"
        logger.warning(
            "Domain exception handled",
            extra={
                "operation": request.url.path,
                "outcome": "rejected",
                "error_code": exc.code,
            },
        )
        return _error_response(
            status_code=exc.status_code,
            code=exc.code,
            message=message,
            language=lang,
            details=exc.details,
            extra_headers=extra_headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        lang = _request_language(request)
        field_errors: list[dict[str, str]] = []
        primary_key = "validation.failed"

        for error in exc.errors():
            loc_parts = [str(part) for part in error.get("loc", []) if part != "body"]
            field_name = ".".join(loc_parts) or "request"
            err_type = error.get("type", "")
            err_msg = str(error.get("msg", ""))

            if "idempotency-key" in field_name.lower() and err_type == "missing":
                primary_key = "idempotency.missing_key"
                localized_reason = translator.translate("idempotency.missing_key", language=lang)
            elif "quantity" in field_name.lower() and (
                "greater_than" in err_type or "positive" in err_msg.lower()
            ):
                primary_key = "validation.invalid_quantity"
                localized_reason = translator.translate(
                    "validation.invalid_quantity", language=lang
                )
            elif "stock" in field_name.lower() and "greater_than_equal" in err_type:
                primary_key = "validation.negative_stock"
                localized_reason = translator.translate("validation.negative_stock", language=lang)
            else:
                localized_reason = translator.translate(
                    "validation.invalid_field",
                    language=lang,
                    params={"field": field_name},
                )

            field_errors.append({"field": field_name, "error": localized_reason})

        message = translator.translate(primary_key, language=lang)
        return _error_response(
            status_code=422,
            code="VALIDATION_ERROR",
            message=message,
            language=lang,
            details={"errors": field_errors},
        )

    @app.exception_handler(OperationalError)
    async def handle_operational_error(request: Request, exc: OperationalError) -> JSONResponse:
        lang = _request_language(request)
        UNEXPECTED_ERRORS_TOTAL.labels(error_code="DATABASE_UNAVAILABLE").inc()
        logger.error(
            "Database operational error",
            extra={
                "operation": request.url.path,
                "outcome": "error",
                "error_code": "DATABASE_UNAVAILABLE",
            },
            exc_info=exc,
        )
        message = translator.translate("error.database_unavailable", language=lang)
        return _error_response(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message=message,
            language=lang,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        lang = _request_language(request)
        message = translator.translate("error.http_error", language=lang)
        return _error_response(
            status_code=exc.status_code,
            code=f"HTTP_{exc.status_code}",
            message=message,
            language=lang,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        lang = _request_language(request)
        UNEXPECTED_ERRORS_TOTAL.labels(error_code="INTERNAL_SERVER_ERROR").inc()
        logger.error(
            "Unhandled server exception",
            extra={
                "operation": request.url.path,
                "outcome": "error",
                "error_code": "INTERNAL_SERVER_ERROR",
            },
            exc_info=exc,
        )
        message = translator.translate("error.internal_server_error", language=lang)
        return _error_response(
            status_code=500,
            code="INTERNAL_SERVER_ERROR",
            message=message,
            language=lang,
        )
