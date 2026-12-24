"""Smoke verification script confirming liveness, readiness, auth gate, and headers."""

from __future__ import annotations

import argparse
import sys

import httpx


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")

    with httpx.Client(base_url=base, timeout=10.0) as client:
        health = client.get("/health")
        assert health.status_code == 200, f"/health returned {health.status_code}"
        assert health.headers.get("X-Content-Type-Options") == "nosniff"
        assert health.headers.get("X-Frame-Options") == "DENY"

        ready = client.get("/ready")
        assert ready.status_code == 200, f"/ready returned {ready.status_code}"

        # Unauthenticated business endpoint must deny access (LEX-001).
        unauth = client.get("/api/v1/inventory")
        assert unauth.status_code == 401, (
            f"Expected 401 on unauth /inventory, got {unauth.status_code}"
        )

    print(f"PASS: Smoke checks succeeded against {base}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
