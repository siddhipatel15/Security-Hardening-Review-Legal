"""Regression test for LEX-003: Security headers, strict CORS, and prod OpenAPI gating."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.main import create_app


def test_security_headers_attached_to_responses(security_env: dict[str, Any]) -> None:
    client = security_env["client"]
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "frame-ancestors 'none'" in resp.headers["Content-Security-Policy"]

    api_resp = client.get("/api/v1/inventory")
    assert api_resp.status_code == 401
    assert api_resp.headers["Cache-Control"] == "no-store"


def test_production_disables_docs_and_rejects_debug_and_wildcard_cors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            app_debug=True,
            database_url="postgresql+psycopg://app:StrongPass99!@db:5432/lexshield",
            jwt_secret_key="A" * 40,
            hsts_enabled=True,
        )

    with pytest.raises(ValidationError):
        Settings(
            app_env="development",
            allowed_origins="*",
            cors_allow_credentials=True,
            database_url="sqlite:///:memory:",
        )

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("APP_DEBUG", "false")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://app:StrongPass99!@db:5432/lexshield")
    monkeypatch.setenv("JWT_SECRET_KEY", "x9K2mP7qR4tW8yB1nC5vZ3jL6hF0dS2aE4uI")
    monkeypatch.setenv("HSTS_ENABLED", "true")
    monkeypatch.delenv("ENABLE_DOCS", raising=False)
    get_settings.cache_clear()
    prod_app = create_app()
    assert prod_app.docs_url is None
    assert prod_app.redoc_url is None
    assert prod_app.openapi_url is None
    get_settings.cache_clear()
