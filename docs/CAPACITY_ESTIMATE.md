# LexShield — One-Page 10× Capacity Estimate

> **Important**: Client traffic figures are **provisional planning assumptions** (not confirmed by the client). Hardware capacities are **engineering estimates**, not measured throughput from a live 10× benchmark (Docker daemon was unavailable during local build; Locust scripts are ready under `load_tests/`).

## 1. Workload Assumptions & 10× Target

| Metric | Normal Baseline (1×) | Peak Target (10×) | Basis |
|---|---|---|---|
| Concurrent users | 100 | 1,000 | Provisional assumption |
| Offered request rate (`RPS`) | 20 RPS | **200 RPS** | `target_rps = 20 × 10` |
| Read / Write / Auth mix | 65% / 25% / 10% | 130 / 50 / 20 RPS | Inventory read-heavy + reservations + login |
| Avg transferred bytes/request | 2.5 KB | 2.5 KB | JSON envelope + security headers |
| Latency objective (P95, non-auth) | < 250 ms | **< 500 ms** | Provisional SLO |
| Error rate objective (5xx) | < 0.5% | **< 1.0%** | Provisional SLO |
| Availability objective | 99.5% | **99.9%** | Redundant replicas |

## 2. Resource Sizing & Database Connection Budget

| Layer | Formula / Assumption | Estimated Allocation (10× + ~40% Margin) |
|---|---|---|
| **FastAPI Replicas** | `ceil(200 RPS / ~65 RPS/replica) = 4` (with Argon2id auth CPU overhead) | **4 replicas × 2 workers** (2 vCPU, 1 GiB RAM each) — local Compose shows 2-replica topology |
| **Argon2id Memory** | `20 login RPS × 19 MiB` worst-case concurrent bursts (~150 ms hash) | ~3–5 concurrent hashes ≈ **100 MiB/s spike headroom** (bounded by login rate limiter) |
| **PostgreSQL 16** | `4 × 2 × (pool 10 + overflow 5) = 120` max conns (< `max_connections=200`, leaving 80 for workers/admin/migrations) | **4 vCPU, 8 GiB RAM, 100 GiB NVMe SSD** (plus PgBouncer recommended beyond 4 replicas) |
| **Redis 7 (Auth + AOF)** | Rate-limit keys (~200 B × 50k) + JTI blocklist (~100 B × 50k) + Celery broker | **1 vCPU, 1 GiB RAM** (`maxmemory 512mb`, `noeviction`) |
| **Nginx Reverse Proxy** | Stateless TLS 1.3 termination & `limit_req` | **2 vCPU, 1 GiB RAM** (2 HA nodes behind cloud LB in full prod) |
| **Monitoring Stack** | Prometheus (15d TSDB) + Grafana + Alertmanager | **2 vCPU, 4 GiB RAM, 50 GiB SSD** |
| **Celery Worker + Beat** | Periodic expiry scan every 30s (batch 100) | **1 vCPU, 1 GiB RAM** |

## 3. Bandwidth & Storage Projections (12-Month)

- **Network Bandwidth (10×)**: `200 RPS × 2,500 B × 8 bits = 4.0 Mbps` steady peak (~**10 Mbps** provisioned headroom incl. TLS overhead).
- **Database Storage**: ~150k orders/reservations + ~2M audit rows/yr ≈ **~2.5 GiB data + ~1.5 GiB indexes + 50% growth/WAL headroom ≈ ~10 GiB/yr** (100 GiB SSD gives multi-year headroom).
- **Backups**: Daily `pg_dump` gzipped (~1 GiB/day × 30d local/encrypted object retention) ≈ **30–50 GiB** off-host backup storage.

## 4. Scaling Strategy & Bottlenecks

1. **Horizontal API Scaling**: FastAPI instances are stateless; JWTs, revocation, and rate limits live in Redis. Add replicas behind Nginx up to the PgBouncer/DB CPU ceiling.
2. **Primary Bottleneck**: PostgreSQL row-level locking (`SELECT ... FOR UPDATE`) on hot SKUs and Argon2id CPU during login bursts. Mitigate with short transactions, canonical lock order, connection pooling (`PgBouncer`), and read replicas for non-locking list/search queries.
3. **Zero Security Degradation**: Rate limiting, RBAC, Argon2id, and audit logging remain enabled at 10× load; scaling is solved by capacity and pooling, never by disabling controls.
4. **Uncertainty**: Sustain-rate figures (`~65 RPS/replica`) must be validated with real Locust runs (`load_tests/locustfile.py`) against target production-class hardware before procurement. See [CAPACITY_APPENDIX.md](CAPACITY_APPENDIX.md) for full calculations.
