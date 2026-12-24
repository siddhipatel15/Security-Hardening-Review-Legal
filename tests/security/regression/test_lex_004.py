"""Regression test for LEX-004: Compose network isolation, Redis auth, and Nginx proxy rules."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_compose_hardening_and_redis_authentication() -> None:
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    prod = (ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8")
    nginx = (ROOT / "nginx" / "nginx.conf").read_text(encoding="utf-8")
    nginx_prod = (ROOT / "nginx" / "production.conf").read_text(encoding="utf-8")

    assert "--requirepass" in compose
    assert "--appendonly" in compose
    assert "no-new-privileges:true" in compose
    assert "127.0.0.1:5432:5432" in compose
    assert "127.0.0.1:6379:6379" in compose
    assert "ports: !reset []" in prod
    assert "location /metrics" in nginx and "deny all;" in nginx
    assert "ssl_protocols TLSv1.2 TLSv1.3;" in nginx_prod
