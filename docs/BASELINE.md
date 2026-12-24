# Baseline Snapshot — Inventory Reservation Engine (Legal)

## 1. Baseline Identification

| Attribute | Value |
|---|---|
| Source Project | `T1 Inventory Reservation Engine — Legal` (unmodified) |
| Working Copy | `lexshield-security-hardening/` |
| Immutable Baseline Commit | `87bc6a8485e58656fcbfe0571663a63274752373` |
| Baseline Tag | `baseline-v1.0.0` |
| Snapshot Date | 2026-12-24 |
| Total Tracked Baseline Files | 87 files, 7,317 insertions |

## 2. Existing Architecture and Stack

- **Framework**: FastAPI `0.115.11` served by Uvicorn `0.34.0`
- **Database**: PostgreSQL 16 (Alpine in Docker Compose), SQLAlchemy `2.0.38` (synchronous ORM with `SELECT ... FOR UPDATE`), `psycopg[binary]` `3.2.5`, Alembic `1.14.1`
- **Broker / Cache**: Redis 7 (Alpine), `redis` `5.2.1`
- **Background Workers**: Celery `5.4.0` + Celery Beat (`kombu==5.4.2`, `amqp==5.3.1`, `billiard==4.2.1`, `vine==5.1.0`)
- **Validation & Settings**: Pydantic `2.10.6`, Pydantic Settings `2.8.1`, `python-dotenv` `1.0.1`
- **Localization**: Custom UTF-8 JSON translator supporting `en`, `hi`, `gu` via `Accept-Language` negotiation
- **Testing & Linting**: `pytest==8.3.5`, `pytest-cov==6.0.0`, `pytest-html==4.1.1`, `httpx==0.28.1`, `ruff==0.9.9`
- **Container & CI**: Single-stage `Dockerfile` (`python:3.12-slim`), `docker-compose.yml`, `docker-compose.test.yml`, `.github/workflows/ci.yml`

## 3. Baseline Application Entry Points

| Method | Path | Purpose | Auth in Baseline |
|---|---|---|---|
| `GET` | `/health` | Liveness probe | None |
| `GET` | `/ready` | PostgreSQL + Redis readiness probe | None |
| `GET` | `/docs`, `/redoc`, `/openapi.json` | API documentation | None (unconditional) |
| `POST` | `/api/v1/inventory` | Create inventory SKU | **None** |
| `GET` | `/api/v1/inventory` | List/search inventory | **None** |
| `GET` | `/api/v1/inventory/{inventory_id}` | Get inventory item | **None** |
| `PATCH` | `/api/v1/inventory/{inventory_id}` | Update inventory item | **None** |
| `POST` | `/api/v1/inventory/{inventory_id}/adjust-stock` | Adjust total stock | **None** |
| `POST` | `/api/v1/orders` | Create employee order | **None** |
| `GET` | `/api/v1/orders` | List all employee orders | **None** |
| `GET` | `/api/v1/orders/{order_id}` | Retrieve order by ID | **None** |
| `POST` | `/api/v1/reservations` | Reserve inventory atomically | **None** |
| `GET` | `/api/v1/reservations` | List all reservations | **None** |
| `GET` | `/api/v1/reservations/{reservation_id}` | Retrieve reservation by ID | **None** |
| `POST` | `/api/v1/reservations/{reservation_id}/confirm` | Confirm reservation | **None** |
| `POST` | `/api/v1/reservations/{reservation_id}/cancel` | Cancel reservation | **None** |

## 4. Existing Security Controls Observed (Positive Baseline)

1. **Parameterized ORM Queries**: All repository queries use SQLAlchemy 2.x `select()` constructs — no raw concatenated SQL strings were found.
2. **Row-Level Locking & Canonical Lock Order**: `SELECT ... FOR UPDATE` with canonical order (`Inventory -> Order -> Reservation`) prevents overselling and deadlocks.
3. **Database Integrity Constraints**: Alembic `0001_initial_schema.py` defines `CHECK`, `UNIQUE`, and `ON DELETE RESTRICT` foreign keys.
4. **Input Validation**: Pydantic v2 schemas enforce types, length bounds, UUID parsing, and positive quantities.
5. **Non-Root Container User**: Baseline `Dockerfile` creates and switches to system user `appuser`.
6. **JSON Structured Logging & Correlation IDs**: `JsonLogFormatter` emits UTC ISO timestamps with `request_id`.
7. **Centralized Exception Handling**: Client-facing HTTP responses return localized generic messages without raw Python tracebacks.
8. **Safe Celery Serialization**: `task_serializer="json"`, `accept_content=["json"]`, `result_serializer="json"` (no pickle).

## 5. Missing Security & Production Controls Observed

- No user accounts, password hashing, JWT authentication, or RBAC/ownership enforcement.
- No Redis-backed distributed rate limiting or login brute-force protection.
- No HTTP security headers middleware, CORS policy, or production OpenAPI gating.
- No Nginx reverse proxy, TLS termination, or multi-replica load balancing.
- No persistent `audit_logs` table or secret redaction filter in logging.
- No Prometheus metrics, Grafana dashboards, or Alertmanager rules.
- Exposed PostgreSQL (`5432`) and unauthenticated Redis (`6379`) ports in `docker-compose.yml`.
- Weak default credential fallback (`change_me`) without startup production validation.
- Unpinned Docker base image digest and mutable GitHub Actions tags.
- No automated security scanning (`bandit`, `pip-audit`, `gitleaks`, `trivy`, `zap`) or SBOM.

## 6. Pre-Existing Test Artifact Note

The copied T1 directory included a historical JUnit XML artifact from the original T1 run:
- File: `reports/test-results.xml` (timestamp `2026-12-22T11:03:07.742070+00:00`, hostname `a932564dca4e`).
- Historical T1 result: **75 tests, 0 failures, 0 errors, 0 skipped** in `100.894s`.
- This is explicitly recorded as **historical T1 evidence**, not a re-run executed during this T4 session. Fresh T4 test execution results are tracked separately under `reports/tests/`.

## 7. Workload Planning Assumptions (Provisional — Unconfirmed by Client)

| Parameter | Normal Expected | 10× Target | Status |
|---|---|---|---|
| Concurrent users | 100 | 1,000 | Provisional assumption |
| Request rate (RPS) | 20 RPS | 200 RPS | Provisional assumption |
| Read / Write / Auth mix | 65% / 25% / 10% | 65% / 25% / 10% | Provisional assumption |
| Availability target | 99.5% | 99.9% | Provisional target |
| P95 latency (non-auth) | < 250 ms | < 500 ms | Provisional target |
| Capacity multiplier | 1× | 10× | Mandatory internship constraint |

These values are **planning assumptions** for engineering sizing and must be confirmed with the client prior to production procurement.
