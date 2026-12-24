"""Regression test for LEX-006: Redis-backed login throttling & fail-closed behavior."""

from __future__ import annotations

from typing import Any


def test_login_rate_limiting_returns_429_and_retry_after(security_env: dict[str, Any]) -> None:
    client = security_env["client"]
    email = security_env["lawyer_a"].email

    # Configured LOGIN_MAX_ATTEMPTS_PER_ACCOUNT = 3 in fixture.
    r1 = client.post("/api/v1/auth/login", json={"email": email, "password": "WrongPassword1!"})
    r2 = client.post("/api/v1/auth/login", json={"email": email, "password": "WrongPassword2!"})
    r3 = client.post("/api/v1/auth/login", json={"email": email, "password": "WrongPassword3!"})
    assert r1.status_code == 401
    assert r2.status_code == 401
    assert r3.status_code == 429
    assert int(r3.headers["Retry-After"]) > 0

    # Subsequent attempt even with correct password must remain throttled during cooldown.
    r4 = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": security_env["password"]},
    )
    assert r4.status_code == 429


def test_login_fails_closed_when_redis_unavailable(security_env: dict[str, Any]) -> None:
    client = security_env["client"]
    security_env["redis"].fail_next = True
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": security_env["admin"].email, "password": security_env["password"]},
    )
    assert resp.status_code == 503
