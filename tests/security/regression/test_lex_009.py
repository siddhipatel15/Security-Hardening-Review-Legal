"""Regression test for LEX-009: Persistent audit trail, log redaction, & Prometheus metrics."""

from __future__ import annotations

from typing import Any

from app.security.redaction import redact_text, sanitize_metadata


def test_redaction_strips_tokens_passwords_and_dsn_credentials() -> None:
    sample_jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.signaturepart12345"
    assert "[REDACTED]" in redact_text(f"Authorization: Bearer {sample_jwt}")
    assert sample_jwt not in redact_text(f"token={sample_jwt}")

    dsn = "postgresql+psycopg://lexuser:SuperSecretPass99@db:5432/lexshield"
    redacted_dsn = redact_text(dsn)
    assert "SuperSecretPass99" not in redacted_dsn
    assert "[REDACTED]" in redacted_dsn

    meta = sanitize_metadata({"password": "MySecretPassword!", "sku": "LEG-001"})
    assert meta["password"] == "[REDACTED]"
    assert meta["sku"] == "LEG-001"


def test_audit_log_records_login_and_authz_denial_and_metrics_exposed(
    security_env: dict[str, Any],
) -> None:
    client = security_env["client"]
    admin = security_env["admin"]
    lawyer_a = security_env["lawyer_a"]

    # Successful admin login creates audit log entry.
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": admin.email, "password": security_env["password"]},
    )
    assert login_resp.status_code == 200
    admin_hdr = {"Authorization": f"Bearer {login_resp.json()['data']['access_token']}"}

    # Lawyer denied on /users creates authz denial audit entry.
    lawyer_hdr = {"Authorization": f"Bearer {security_env['token_for'](lawyer_a)}"}
    assert client.get("/api/v1/users", headers=lawyer_hdr).status_code == 403

    logs_resp = client.get("/api/v1/audit-logs?page=1&page_size=50", headers=admin_hdr)
    assert logs_resp.status_code == 200
    actions = [entry["action"] for entry in logs_resp.json()["data"]["items"]]
    assert "auth.login" in actions
    assert "authz.denied.users:read" in actions

    metrics_resp = client.get("/metrics")
    assert metrics_resp.status_code == 200
    assert "lexshield_http_requests_total" in metrics_resp.text
    assert "lexshield_auth_events_total" in metrics_resp.text
    assert "lexshield_authz_denials_total" in metrics_resp.text
    # Ensure no emails/PII leaked into metric labels.
    assert admin.email not in metrics_resp.text
