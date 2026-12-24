"""Low-cardinality Prometheus metrics for observability and alerting (LEX-009)."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

HTTP_REQUESTS_TOTAL = Counter(
    "lexshield_http_requests_total",
    "Total HTTP requests handled by LexShield API.",
    ["method", "route", "status_code"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "lexshield_http_request_duration_seconds",
    "HTTP request latency distribution in seconds.",
    ["method", "route"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

HTTP_ACTIVE_REQUESTS = Gauge(
    "lexshield_http_active_requests",
    "Number of HTTP requests currently in flight.",
)

AUTH_EVENTS_TOTAL = Counter(
    "lexshield_auth_events_total",
    "Authentication outcomes (never labeled with usernames, emails, or IPs).",
    ["outcome"],
)

AUTHZ_DENIALS_TOTAL = Counter(
    "lexshield_authz_denials_total",
    "Authorization denials by resource type.",
    ["resource_type"],
)

RATE_LIMIT_REJECTIONS_TOTAL = Counter(
    "lexshield_rate_limit_rejections_total",
    "Requests rejected by distributed rate limiting.",
    ["scope"],
)

UNEXPECTED_ERRORS_TOTAL = Counter(
    "lexshield_unexpected_errors_total",
    "Unhandled application errors caught by centralized handlers.",
    ["error_code"],
)

DEPENDENCY_UP = Gauge(
    "lexshield_dependency_up",
    "Health status of backing dependencies (1=up, 0=down).",
    ["dependency"],
)


def _route_label(request: Request) -> str:
    """Return low-cardinality route template rather than raw IDs/paths."""
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    if isinstance(path, str):
        return path
    return "unmatched"


class PrometheusMiddleware(BaseHTTPMiddleware):
    """Collects request counts, latency histograms, and in-flight gauge."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if request.url.path == "/metrics":
            return await call_next(request)

        method = request.method
        HTTP_ACTIVE_REQUESTS.inc()
        start = time.perf_counter()
        status_code = "500"
        try:
            response = await call_next(request)
            status_code = str(response.status_code)
            return response
        finally:
            elapsed = time.perf_counter() - start
            route = _route_label(request)
            HTTP_REQUESTS_TOTAL.labels(method=method, route=route, status_code=status_code).inc()
            HTTP_REQUEST_DURATION_SECONDS.labels(method=method, route=route).observe(elapsed)
            HTTP_ACTIVE_REQUESTS.dec()


def metrics_response() -> Response:
    """Serialize current Prometheus registry payload."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
