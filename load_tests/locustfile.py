"""Locust performance and 10x capacity evaluation suite (authorized local/staging only).

Usage:
  locust -f load_tests/locustfile.py --host http://127.0.0.1:8080 \
    --users 100 --spawn-rate 10 --run-time 2m --headless \
    --csv reports/performance/normal/results --html reports/performance/normal/report.html

Configure synthetic credentials via environment variables (never hard-code real creds):
  LEXSHIELD_LOAD_EMAIL, LEXSHIELD_LOAD_PASSWORD
"""

from __future__ import annotations

import os

from locust import HttpUser, between, task


class LegalStaffUser(HttpUser):
    """Simulates authenticated corporate law firm staff browsing and reserving inventory."""

    wait_time = between(2.0, 5.0)
    token: str | None = None

    def on_start(self) -> None:
        email = os.getenv("LEXSHIELD_LOAD_EMAIL", "loadtest.user@example.invalid")
        password = os.getenv("LEXSHIELD_LOAD_PASSWORD", "")
        if not password:
            return
        resp = self.client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
            name="/api/v1/auth/login",
        )
        if resp.status_code == 200:
            self.token = resp.json().get("data", {}).get("access_token")

    def _auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    @task(5)
    def browse_inventory(self) -> None:
        if not self.token:
            self.client.get("/health", name="/health")
            return
        self.client.get(
            "/api/v1/inventory?page=1&page_size=20",
            headers=self._auth_headers(),
            name="/api/v1/inventory",
        )

    @task(2)
    def view_own_orders(self) -> None:
        if not self.token:
            return
        self.client.get(
            "/api/v1/orders?page=1&page_size=20",
            headers=self._auth_headers(),
            name="/api/v1/orders",
        )

    @task(2)
    def view_own_reservations(self) -> None:
        if not self.token:
            return
        self.client.get(
            "/api/v1/reservations?page=1&page_size=20",
            headers=self._auth_headers(),
            name="/api/v1/reservations",
        )

    @task(1)
    def health_probe(self) -> None:
        self.client.get("/health", name="/health")
