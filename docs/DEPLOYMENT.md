# LexShield — Deployment Guide

## 1. Prerequisites

- Docker Engine + Docker Compose v2+
- Python 3.12+ (for local smoke verification scripts)
- Strong secrets provisioned outside Git (never commit `.env` or TLS private keys)
- Authorized host / staging / local environment only

## 2. Environment Setup

```bash
cp .env.example .env
# Generate strong random JWT signing key:
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Update `.env` with strong unique values for:
- `POSTGRES_PASSWORD` (migration/admin role)
- `LEXSHIELD_APP_PASSWORD` (least-privilege runtime role)
- `MIGRATION_DATABASE_URL` & `DATABASE_URL`
- `REDIS_PASSWORD`, `REDIS_URL`, `CELERY_BROKER_URL`
- `JWT_SECRET_KEY` (>= 32 random bytes)
- `GRAFANA_ADMIN_PASSWORD`

## 3. Local Hardened Stack Startup

```bash
docker compose up --build -d
python scripts/smoke_test.py --base-url http://127.0.0.1:8080
```

Services started:
- `nginx` (`127.0.0.1:8080` — load balances `api-1` & `api-2`, blocks `/metrics`)
- `api-1`, `api-2` (internal network only, read-only rootfs, `cap_drop: ALL`, `no-new-privileges`)
- `postgres` (`127.0.0.1:5432` in dev; no host port in prod), `migrate` (runs Alembic `upgrade head`)
- `redis` (`127.0.0.1:6379` in dev; no host port in prod; `--requirepass` + AOF)
- `celery-worker`, `celery-beat`
- `prometheus` (`127.0.0.1:9090`), `alertmanager` (`127.0.0.1:9093`), `grafana` (`127.0.0.1:3000`)

## 4. Production Deployment (TLS 1.3 + Zero Exposed Data Ports)

```bash
# Provision TLS certs (e.g., Let's Encrypt / Certbot) into /etc/letsencrypt/live/lexshield/
docker compose -f docker-compose.yml -f docker-compose.prod.yml config > /dev/null
docker compose -f docker-compose.yml -f docker-compose.prod.yml run --rm migrate
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
python scripts/smoke_test.py --base-url https://<AUTHORIZED_DOMAIN>
```

Or use the release helper script with an immutable registry digest:
```bash
./scripts/deploy.sh ghcr.io/<OWNER>/lexshield-security-hardening@sha256:<DIGEST>
```

## 5. Honest Deployment Proof Status

- **Public Live URL**: Not provisioned (no paid cloud infrastructure authorized).
- **Local Docker Compose Runtime**: Docker Desktop daemon pipe (`npipe:////./pipe/dockerDesktopLinuxEngine`) was stopped during this build session, so live container startup evidence under `reports/deployment/` is **pending Docker Desktop start**. All Compose files, Nginx configs, monitoring configs, and `scripts/smoke_test.py` are committed and ready to execute once Docker Desktop is running.
