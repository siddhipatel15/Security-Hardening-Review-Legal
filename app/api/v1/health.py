"""Health and readiness probe endpoints."""

from __future__ import annotations

from typing import Any

import redis
from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from app.core.config import Settings, get_settings
from app.core.database import check_database_connection
from app.core.dependencies import get_language
from app.i18n.translator import translator
from app.schemas.common import ApiResponse

router = APIRouter(tags=["Health"])


def _check_redis_connection(redis_url: str) -> bool:
    client = None
    try:
        client = redis.Redis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=2)
        return bool(client.ping())
    except Exception:
        return False
    finally:
        if client is not None:
            client.close()


@router.get(
    "/health",
    response_model=ApiResponse[dict[str, str]],
    summary="Liveness check",
    description="Indicates that the API process is running.",
)
def liveness(
    language: str = Depends(get_language),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[dict[str, str]]:
    return ApiResponse(
        success=True,
        code="SERVICE_ALIVE",
        message=translator.translate("health.alive", language=language),
        data={"status": "alive", "version": settings.app_version},
    )


@router.get(
    "/ready",
    response_model=ApiResponse[dict[str, Any]],
    summary="Readiness check",
    description="Verifies connectivity to PostgreSQL and Redis.",
    responses={503: {"description": "One or more dependencies are unavailable."}},
)
def readiness(
    language: str = Depends(get_language),
    settings: Settings = Depends(get_settings),
) -> JSONResponse:
    db_ok = check_database_connection()
    redis_ok = _check_redis_connection(settings.redis_url)
    checks = {
        "database": "up" if db_ok else "down",
        "redis": "up" if redis_ok else "down",
    }

    if db_ok and redis_ok:
        payload = {
            "success": True,
            "code": "SERVICE_READY",
            "message": translator.translate("health.ready", language=language),
            "data": {"status": "ready", "checks": checks},
        }
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=payload,
            headers={"Content-Language": language},
        )

    payload = {
        "success": False,
        "code": "SERVICE_UNAVAILABLE",
        "message": translator.translate("health.unavailable", language=language),
        "details": {"checks": checks},
    }
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content=payload,
        headers={"Content-Language": language},
    )
