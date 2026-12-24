"""Regression test for LEX-008: X-Request-ID validation & SQL ILIKE wildcard escaping."""

from __future__ import annotations

import uuid
from typing import Any

from app.middleware.request_id import sanitize_request_id
from app.repositories.inventory_repository import escape_like_pattern


def test_request_id_sanitization_rejects_injection_and_oversized_values() -> None:
    assert sanitize_request_id("valid-req_123.abc") == "valid-req_123.abc"

    for malicious in [
        "bad\r\ninjected: true",
        "spaces are not allowed",
        "a" * 200,
        "<script>alert(1)</script>",
    ]:
        sanitized = sanitize_request_id(malicious)
        # Must fall back to a clean server-generated UUIDv4.
        assert uuid.UUID(sanitized).version == 4


def test_ilike_wildcard_escaping_prevents_wildcard_abuse(security_env: dict[str, Any]) -> None:
    assert escape_like_pattern("100%_test\\ok") == "100\\%\\_test\\\\ok"

    client = security_env["client"]
    headers = {"Authorization": f"Bearer {security_env['token_for'](security_env['lawyer_a'])}"}
    resp = client.get("/api/v1/inventory?search=%", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["data"]["pagination"]["total"] == 0
