"""Regression test for LEX-001: Missing authentication & RBAC on business endpoints."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from app.security.jwt_handler import create_access_token


def test_unauthenticated_requests_denied_on_all_business_endpoints(
    security_env: dict[str, Any],
) -> None:
    client = security_env["client"]
    item_id = security_env["item"].id

    protected = [
        ("GET", "/api/v1/inventory"),
        ("POST", "/api/v1/inventory"),
        ("GET", f"/api/v1/inventory/{item_id}"),
        ("POST", f"/api/v1/inventory/{item_id}/adjust-stock"),
        ("GET", "/api/v1/orders"),
        ("POST", "/api/v1/orders"),
        ("GET", "/api/v1/reservations"),
        ("POST", "/api/v1/reservations"),
        ("GET", "/api/v1/users"),
        ("GET", "/api/v1/audit-logs"),
        ("GET", "/api/v1/auth/me"),
    ]
    for method, path in protected:
        resp = client.request(method, path)
        assert resp.status_code == 401, f"{method} {path} returned {resp.status_code}"
        assert resp.headers.get("WWW-Authenticate") == "Bearer"


def test_rbac_blocks_low_privilege_users_from_admin_and_stock_mutations(
    security_env: dict[str, Any],
) -> None:
    client = security_env["client"]
    lawyer_headers = {
        "Authorization": f"Bearer {security_env['token_for'](security_env['lawyer_a'])}"
    }
    item_id = security_env["item"].id

    assert client.get("/api/v1/inventory", headers=lawyer_headers).status_code == 200
    assert (
        client.post(
            f"/api/v1/inventory/{item_id}/adjust-stock",
            headers=lawyer_headers,
            json={"delta": 100},
        ).status_code
        == 403
    )
    assert client.get("/api/v1/users", headers=lawyer_headers).status_code == 403
    assert client.get("/api/v1/audit-logs", headers=lawyer_headers).status_code == 403


def test_expired_malformed_and_revoked_tokens_rejected(security_env: dict[str, Any]) -> None:
    client = security_env["client"]
    admin = security_env["admin"]

    expired, _ = create_access_token(
        user_id=admin.id, role=admin.role, expires_delta=timedelta(minutes=-5)
    )
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code
        == 401
    )
    assert (
        client.get(
            "/api/v1/auth/me", headers={"Authorization": "Bearer not-a-real.jwt.token"}
        ).status_code
        == 401
    )

    valid_token = security_env["token_for"](admin)
    headers = {"Authorization": f"Bearer {valid_token}"}
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200
    # After logout revocation, token must immediately fail with 401.
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
