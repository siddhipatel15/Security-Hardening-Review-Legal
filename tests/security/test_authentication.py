"""Additional authentication, localization, and JWT security tests."""

from __future__ import annotations

from typing import Any

import jwt
import pytest

from app.core.config import get_settings
from app.security.jwt_handler import JWTValidationError, decode_access_token


def test_inactive_account_and_unknown_email_return_generic_401(
    security_env: dict[str, Any],
) -> None:
    client = security_env["client"]
    r_inactive = client.post(
        "/api/v1/auth/login",
        json={"email": security_env["inactive"].email, "password": security_env["password"]},
    )
    r_unknown = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.invalid", "password": security_env["password"]},
    )
    assert r_inactive.status_code == 401
    assert r_unknown.status_code == 401
    assert r_inactive.json()["message"] == r_unknown.json()["message"]


def test_jwt_rejects_wrong_signature_and_wrong_issuer(security_env: dict[str, Any]) -> None:
    settings = get_settings()
    wrong_sig = jwt.encode(
        {
            "sub": str(security_env["admin"].id),
            "role": "ADMIN",
            "jti": "abc",
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "iat": 1700000000,
            "exp": 9999999999,
            "typ": "access",
        },
        "wrong-attacker-secret-key-1234567890",
        algorithm="HS256",
    )
    with pytest.raises(JWTValidationError):
        decode_access_token(wrong_sig)

    wrong_iss = jwt.encode(
        {
            "sub": str(security_env["admin"].id),
            "role": "ADMIN",
            "jti": "abc",
            "iss": "evil-issuer",
            "aud": settings.jwt_audience,
            "iat": 1700000000,
            "exp": 9999999999,
            "typ": "access",
        },
        settings.jwt_secret_key,
        algorithm="HS256",
    )
    with pytest.raises(JWTValidationError):
        decode_access_token(wrong_iss)


def test_localized_auth_error_responses_preserve_en_hi_gu(security_env: dict[str, Any]) -> None:
    client = security_env["client"]
    for lang in ("en", "hi", "gu"):
        resp = client.get("/api/v1/inventory", headers={"Accept-Language": lang})
        assert resp.status_code == 401
        assert resp.headers["Content-Language"] == lang
        assert resp.json()["code"] == "AUTHENTICATION_REQUIRED"


def test_admin_can_provision_and_deactivate_user_and_password_hash_hidden(
    security_env: dict[str, Any],
) -> None:
    client = security_env["client"]
    admin_hdr = {"Authorization": f"Bearer {security_env['token_for'](security_env['admin'])}"}

    create_resp = client.post(
        "/api/v1/users",
        headers=admin_hdr,
        json={
            "full_name": "New Synthetic Paralegal",
            "email": "paralegal@example.invalid",
            "employee_reference": "EMP-PARA-001",
            "password": "StrongParalegal#2026!",
            "role": "LEGAL_ASSISTANT",
        },
    )
    assert create_resp.status_code == 201
    user_data = create_resp.json()["data"]
    assert "password_hash" not in user_data
    assert "password" not in user_data

    # Deactivate user -> existing JWT minted for them must immediately be rejected.
    token = security_env["token_for"](
        type("U", (), {"id": user_data["id"], "role": user_data["role"]})()
    )
    patch_resp = client.patch(
        f"/api/v1/users/{user_data['id']}",
        headers=admin_hdr,
        json={"is_active": False},
    )
    assert patch_resp.status_code == 200
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code
        == 401
    )
