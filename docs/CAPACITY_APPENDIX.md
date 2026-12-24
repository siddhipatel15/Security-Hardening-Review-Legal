# Capacity Planning Appendix — Detailed Calculations

All figures below are **planning estimates** based on provisional client assumptions unless explicitly tagged as measured.

## 1. Arithmetic Breakdown

### Target Throughput
```text
expected_rps  = 20
multiplier    = 10
target_rps    = expected_rps * multiplier = 200 RPS
```

### Request Mix (10× Peak)
- Reads (`GET /inventory`, `/orders`, `/reservations`): `200 * 0.65 = 130 RPS`
- Writes (`POST /orders`, `/reservations`, `/confirm`, `/cancel`): `200 * 0.25 = 50 RPS`
- Authentication (`POST /auth/login`): `200 * 0.10 = 20 RPS`

### Argon2id Authentication Resource Budget
Baseline parameters (`app/core/config.py`):
- `time_cost = 2`
- `memory_cost = 19,456 KiB` (19 MiB — OWASP Password Storage Cheat Sheet minimum recommendation)
- `parallelism = 1`
- Offloaded off the async event loop via `asyncio.to_thread()`

At `20 login RPS` with an estimated `~50–150 ms` verify time on modern x86_64 vCPU:
- Little's Law concurrency: `L = λ × W = 20 × 0.15 = 3` simultaneous hashes on average (~57 MiB RAM, ~3 cores peak during burst).
- With Nginx + Redis rate limiting preventing credential-stuffing spikes, login concurrency remains bounded.

### Replica Count Estimate
- Planning assumption: `~65 RPS/replica` blended (conservatively accounting for Argon2id CPU + synchronous SQLAlchemy DB round-trips across 2 Uvicorn workers).
- Raw minimum: `ceil(200 / 65) = 4 replicas`.
- Availability / N+1 headroom: deploy **4 replicas** normally; scale to **5 replicas** if sustained CPU > 65% during load testing.

### Database Connection Budget (PostgreSQL `max_connections = 200`)
```text
api_connections     = replicas (4) * workers (2) * (pool_size 10 + max_overflow 5) = 120
celery_connections  = worker concurrency (2) + beat (1) + buffer (7) = 10
ops_reserve         = migrations + backups + monitoring + admin = 20
total_allocated     = 150 / 200 (75% ceiling, 50 free headroom)
```
Beyond 4 replicas, introduce **PgBouncer** in transaction-pooling mode so application replicas scale independently of PostgreSQL backend processes.

### Network Bandwidth
```text
avg_bytes_per_request = 2,500 B (headers + JSON envelope)
bits_per_second       = 200 * 2,500 * 8 = 4,000,000 bps = 4.0 Mbps
with TLS/TCP overhead ≈ 5.5 Mbps; recommend >= 25 Mbps sustained egress
```

### Redis Memory Estimate
- Rate-limit keys (SHA-256 hashed, 15m TTL): `50,000 × 200 B ≈ 10 MB`
- Revoked JWT `jti` entries (15m TTL max): `50,000 × 120 B ≈ 6 MB`
- Celery broker queues (expiry batches): `< 10 MB`
- Overhead & AOF buffer: `~100 MB` → allocate `maxmemory 512mb` (prod) / `256mb` (local dev) with `noeviction`.

### Storage Growth Estimate (12 Months)
- Inventory SKUs: ~5,000 rows (< 5 MB)
- Orders + Reservations: ~150,000 rows/year (~150 MB)
- Audit logs (`audit_logs`): ~2,000,000 rows/year (~2.0 GB incl. JSON metadata)
- Indexes (B-tree + unique + FK): ~1.5 GB
- Operational headroom / WAL / bloat (50%): ~2.0 GB
- Total projected 12-month DB footprint: **~5.7 GB** (provision **100 GB SSD** for IOPS, snapshots, and multi-year retention).

### Monitoring TSDB Estimate
- ~200 active low-cardinality series scraped every 15s from 4 replicas (`288k samples/hr` ≈ `6.9M samples/day`).
- At ~1.5–2 bytes/sample (Prometheus TSDB compression): `~14 MB/day` ≈ **~210 MB / 15 days** (provision 50 GB volume for growth/headroom).

## 2. Measured vs. Estimated Status
- **Measured locally**: Argon2id hash cost/validity and unit/security regression test timings (see `reports/tests/`).
- **Not yet measured**: Live multi-replica PostgreSQL/Redis 10× RPS saturation curve (Docker daemon stopped during local build). Execute `load_tests/locustfile.py` against a staging cluster before finalizing cloud instance purchases.
