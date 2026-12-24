"""Regression test for LEX-010: DB bounded timeouts, least-privilege role, & Redis fail-closed."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.core.database import _build_connect_args

ROOT = Path(__file__).resolve().parents[3]


def test_postgres_connect_and_statement_timeouts_configured() -> None:
    args = _build_connect_args(
        "postgresql+psycopg://lexshield_app:pw@db:5432/lexshield",
        connect_timeout_seconds=5,
        statement_timeout_ms=5000,
    )
    assert args["connect_timeout"] == 5
    assert "statement_timeout=5000" in args["options"]


def test_least_privilege_db_role_script_present() -> None:
    sql = (ROOT / "scripts" / "db_init.sql").read_text(encoding="utf-8")
    assert "NOSUPERUSER" in sql
    assert "NOCREATEDB" in sql
    assert "NOCREATEROLE" in sql
    assert "lexshield_app" in sql


def test_authenticated_route_fails_closed_when_revocation_store_unavailable(
    security_env: dict[str, Any],
) -> None:
    client = security_env["client"]
    headers = {"Authorization": f"Bearer {security_env['token_for'](security_env['admin'])}"}
    security_env["redis"].fail_next = True
    resp = client.get("/api/v1/auth/me", headers=headers)
    assert resp.status_code == 503
