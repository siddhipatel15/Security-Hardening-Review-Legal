# LexShield — Security Monitoring & Observability

## 1. Metrics Collected (Low-Cardinality Only)

Exposed at `GET /metrics` (internal Docker `monitoring` network only; **blocked with `403`** by Nginx externally; optionally protected by `METRICS_BEARER_TOKEN`):

| Metric | Type | Labels | Purpose |
|---|---|---|---|
| `lexshield_http_requests_total` | Counter | `method`, `route`, `status_code` | Request rate & 5xx error ratio |
| `lexshield_http_request_duration_seconds` | Histogram | `method`, `route` | Average, P95, P99 latency |
| `lexshield_http_active_requests` | Gauge | — | In-flight concurrency |
| `lexshield_auth_events_total` | Counter | `outcome` | Login success/fail/revoked/rate-limited |
| `lexshield_authz_denials_total` | Counter | `resource_type` | RBAC & ownership denials |
| `lexshield_rate_limit_rejections_total` | Counter | `scope` | Distributed rate-limit hits |
| `lexshield_unexpected_errors_total` | Counter | `error_code` | Unhandled/DB error counts |
| `lexshield_dependency_up` | Gauge | `dependency` | PostgreSQL/Redis readiness status |

No email addresses, user IDs, raw IPs, tokens, or record identifiers are used as Prometheus labels.

## 2. Grafana Dashboards (Provisioned)

- `monitoring/grafana/dashboards/application.json` — RPS, 5xx ratio, P95/P99 latency, active requests.
- `monitoring/grafana/dashboards/security.json` — Auth outcomes, authz denials, rate-limit rejections, error codes.
- `monitoring/grafana/dashboards/infrastructure.json` — API scrape availability and dependency health (`/ready`).

Every panel references **only** metrics emitted by `app/monitoring/metrics.py` or Prometheus `up`.

## 3. Alert Rules (`monitoring/prometheus/alert_rules.yml`)

- `LexShieldInstanceDown` (critical)
- `LexShieldHigh5xxRate` (critical, > 5% over 5m)
- `LexShieldHighP95Latency` (warning, > 500ms provisional target)
- `LexShieldAuthFailureSpike` (warning)
- `LexShieldAuthzDenialSpike` (warning)
- `LexShieldRateLimitRejections` (info)
- `LexShieldDependencyDown` (critical)

## 4. Persistent Security Audit Logs

Security events (`auth.login`, `auth.logout`, `authz.denied.*`, `users.*`, `inventory.*`, `reservation.*`) are written to PostgreSQL `audit_logs` with redacted `sanitized_metadata` and `request_id` correlation. Queryable strictly by `ADMIN` via `GET /api/v1/audit-logs`.
