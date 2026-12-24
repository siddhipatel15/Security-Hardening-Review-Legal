# Live Local Docker Deployment Verification — LexShield v2.0.0

- **Timestamp (UTC)**: `2026-12-24T06:43Z`
- **Docker Server**: `29.10.2` (Linux engine via Docker Desktop)
- **Host Port Mapping**: `127.0.0.1:8088 -> nginx:8080` (`8080` was occupied by another local host service; configured via `NGINX_PORT=8088` in gitignored `.env`)
- **Monitoring Ports (localhost only)**: Prometheus `127.0.0.1:9090`, Alertmanager `127.0.0.1:9093`, Grafana `127.0.0.1:3000`

## Live Issues Caught & Fixed During Startup

1. **Alembic constraint name (`0002_security_hardening.py`)**: Updated `drop_constraint("reservations_idempotency_key_key")` → `drop_constraint("uq_reservations_idempotency_key")` to match `0001_initial_schema.py`.
2. **Duplicate HTTP security headers (`nginx/nginx.conf`, `nginx/production.conf`)**: Added `proxy_hide_header` for `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` (and `Strict-Transport-Security` in prod) before Nginx `add_header` so headers are emitted once.
3. **Celery worker healthcheck & DB init script (`docker-compose.yml`, `scripts/db_init.sql`)**: Removed redundant `DO $$` block in `db_init.sql`; replaced inherited HTTP healthcheck on `celery-worker` with process check (`healthy`).
4. **Monitoring host publishing (`docker-compose.yml`)**: Connected `prometheus`, `alertmanager`, and `grafana` to `frontend` alongside `monitoring` (still bound strictly to `127.0.0.1`) so localhost UIs are reachable while `api-1`/`api-2` remain internal-only.

## Container Status

| Container | Image | Status | Exposed Port |
|---|---|---|---|
| `lexshield_postgres` | `postgres:16.6-alpine` | healthy | `127.0.0.1:5432` (dev only) |
| `lexshield_redis` | `redis:7.4-alpine` | healthy | `127.0.0.1:6379` (dev only) |
| `lexshield_migrate` | `lexshield-security-hardening-migrate` | Exited (0) | internal |
| `lexshield_api_1` | `lexshield-security-hardening-api-1` | healthy | internal |
| `lexshield_api_2` | `lexshield-security-hardening-api-2` | healthy | internal |
| `lexshield_celery_worker` | `lexshield-security-hardening-celery-worker` | healthy | internal |
| `lexshield_celery_beat` | `lexshield-security-hardening-celery-beat` | Up | internal |
| `lexshield_nginx` | `nginx:1.27-alpine` | Up | `127.0.0.1:8088` |
| `lexshield_prometheus` | `prom/prometheus:v3.1.0` | Up | `127.0.0.1:9090` |
| `lexshield_alertmanager` | `prom/alertmanager:v0.27.0` | Up | `127.0.0.1:9093` |
| `lexshield_grafana` | `grafana/grafana:11.4.0` | Up | `127.0.0.1:3000` |

## Smoke & Live Authenticated E2E Output

```text
PASS: Smoke checks succeeded against http://127.0.0.1:8088
GET /ready -> 200 {'status': 'ready', 'checks': {'database': 'up', 'redis': 'up'}}
GET /docs -> 200
GET /metrics (via Nginx) -> 403
GET /api/v1/inventory (unauth) -> 401
POST /api/v1/auth/login -> 200 AUTH_LOGIN_SUCCEEDED
GET /api/v1/inventory (en) -> 200 en 1 items
GET /api/v1/inventory (hi) -> 200 hi 1 items
GET /api/v1/inventory (gu) -> 200 gu 1 items
GET /api/v1/audit-logs -> 200 ['auth.login']
POST /api/v1/auth/logout -> 200 AUTH_LOGOUT_SUCCEEDED
GET /api/v1/auth/me (after revoke) -> 401
Prometheus active targets: [('lexshield-api-1', 'up'), ('lexshield-api-2', 'up'), ('prometheus', 'up')]
Alertmanager /-/healthy -> 200
Grafana /api/health -> 200
```

> Note: Synthetic demo user (`admin.demo@example.invalid`) and SKU (`LEG-LIVE-001`) exist strictly inside the disposable local PostgreSQL volume (`postgres_data`). No real client data or secrets were committed.
