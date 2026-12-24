# Inventory Reservation Engine — Legal

A production-oriented, concurrency-safe backend API and background expiration engine built for a mid-size corporate law firm using **Python 3.12, FastAPI, PostgreSQL, SQLAlchemy 2.x, Alembic, Redis, Celery, and Celery Beat**.

Employees can place orders and temporarily reserve office and legal inventory (legal document folders, stationery, laptops, printers, legal reference books, and archive storage). PostgreSQL row-level locking guarantees zero overselling under concurrent requests, while a periodic Celery Beat worker automatically reclaims expired reservations. All user-facing API responses support **English (`en`), Hindi (`hi`), and Gujarati (`gu`)** localization from day one.

---

## 1. Problem Statement

When multiple employees request limited inventory simultaneously, naive check-then-act logic causes three operational failures:

- **Overselling:** Concurrent requests read stale available stock and reserve more units than physically exist.
- **Race Conditions:** Interleaved reserve, confirm, cancel, expire, and stock-adjustment operations corrupt inventory counters.
- **Inventory Starvation:** Abandoned or unconfirmed reservations lock stock indefinitely unless automatically expired and released.

## 2. Objectives

- Guarantee strict inventory consistency (`0 <= reserved_stock <= total_stock`).
- Prevent overselling under real concurrent database traffic.
- Ensure atomic commit/rollback boundaries across all state changes.
- Reclaim expired reservations automatically and idempotently.
- Provide full English, Hindi, and Gujarati localization with zero hard-coded user-facing strings in business logic.
- Maintain clean modular architecture, automated tests, CI checks, and clear operational docs.

## 3. Key Features

- **Concurrency-safe reservations** via PostgreSQL `SELECT ... FOR UPDATE` and canonical lock ordering (`Inventory -> Order -> Reservation`).
- **Authoritative derived availability:** `available_stock = total_stock - reserved_stock` (never stored redundantly).
- **Database integrity constraints:** `CHECK`, `UNIQUE`, and `ON DELETE RESTRICT` foreign keys managed strictly via Alembic.
- **Full reservation lifecycle:** `ACTIVE -> CONFIRMED`, `ACTIVE -> CANCELLED`, `ACTIVE -> EXPIRED` with terminal state protection.
- **Idempotency:** Required `Idempotency-Key` header with canonical SHA-256 request payload verification (`200` replay on match, `409` on mismatch).
- **Automatic expiry:** Celery Beat + Redis + Celery worker running `release_expired_reservations` in bounded, fault-isolated batches, plus eager deadline checks during confirm/cancel.
- **Day-one localization:** `en`, `hi`, and `gu` UTF-8 catalogs with `Accept-Language` negotiation (quality values + regional variants), English fallback, and `Content-Language` headers.
- **Observability:** Structured JSON logs with UTC timestamps, `X-Request-ID` correlation, operation names, entity IDs, and sanitized error responses.
- **Interactive API docs:** Swagger UI (`/docs`) and ReDoc (`/redoc`).

## 4. Technology Stack

| Technology | Version / Role |
|---|---|
| Python | 3.12 |
| FastAPI | 0.115.11 — REST API framework & OpenAPI |
| PostgreSQL | 16 (Alpine) — Authoritative relational store |
| SQLAlchemy | 2.0.38 — Synchronous ORM & `with_for_update()` |
| Alembic | 1.14.1 — Database migrations |
| Pydantic / Settings | 2.10.6 / 2.8.1 — Validation & env config |
| Redis | 7 (Alpine) — Celery message broker |
| Celery / Kombu | 5.4.0 / 5.4.2 — Background tasks & Beat scheduler |
| Pytest / HTTPX | 8.3.5 / 0.28.1 — Automated unit/integration/concurrency/e2e tests |
| Ruff | 0.9.9 — Linting & formatting |
| Docker / Compose | Multi-container runtime & isolated test stack |
| GitHub Actions | Continuous integration & report artifacts |

---

## 5. Architecture Diagram

```mermaid
flowchart LR
    Client["Client / Swagger UI"] --> MW["Middleware (Request ID + Language)"]
    MW --> API["FastAPI Routers (/api/v1)"]
    API --> Svc["Service Layer"]
    Svc --> Repo["Repository Layer"]
    Repo --> ORM["SQLAlchemy 2.x (Sync Session)"]
    ORM --> PG["PostgreSQL 16 (Authoritative Store)"]

    Beat["Celery Beat"] --> Redis["Redis 7 (Broker)"]
    Redis --> Worker["Celery Worker"]
    Worker --> Svc

    I18n["Localization (en / hi / gu)"] -.-> MW
    I18n -.-> API
    I18n -.-> Err["Centralized Error Handlers"]
    API --> Err
```

## 6. Database ER Diagram

```mermaid
erDiagram
    INVENTORY ||--o{ RESERVATIONS : "has"
    ORDERS ||--o| RESERVATIONS : "has at most one"

    INVENTORY {
        uuid id PK
        varchar sku UK
        varchar name
        text description
        varchar category
        integer total_stock
        integer reserved_stock
        timestamptz created_at
        timestamptz updated_at
    }

    ORDERS {
        uuid id PK
        varchar order_reference UK
        varchar employee_reference
        varchar status
        timestamptz created_at
        timestamptz updated_at
    }

    RESERVATIONS {
        uuid id PK
        uuid order_id FK, UK
        uuid inventory_id FK
        integer quantity
        varchar status
        varchar idempotency_key UK
        varchar request_hash
        timestamptz expires_at
        timestamptz confirmed_at
        timestamptz cancelled_at
        timestamptz expired_at
        timestamptz created_at
        timestamptz updated_at
    }
```

## 7. Reservation Lifecycle

```mermaid
stateDiagram-v2
    [*] --> ACTIVE : create reservation
    ACTIVE --> CONFIRMED : confirm (before expires_at)
    ACTIVE --> CANCELLED : cancel (before expires_at)
    ACTIVE --> EXPIRED : expire (at or after expires_at)
    CONFIRMED --> [*]
    CANCELLED --> [*]
    EXPIRED --> [*]
```

---

## 8. Project Folder Structure

```text
inventory-reservation-engine/
├── app/
│   ├── main.py
│   ├── api/
│   │   ├── router.py
│   │   └── v1/ (health.py, inventory.py, orders.py, reservations.py)
│   ├── core/ (config.py, database.py, dependencies.py, error_handlers.py, exceptions.py, logging.py)
│   ├── i18n/
│   │   ├── translator.py
│   │   └── locales/ (en.json, hi.json, gu.json)
│   ├── middleware/ (language.py, request_id.py)
│   ├── models/ (base.py, enums.py, inventory.py, order.py, reservation.py)
│   ├── repositories/ (inventory_repository.py, order_repository.py, reservation_repository.py)
│   ├── schemas/ (common.py, inventory.py, order.py, reservation.py)
│   ├── services/ (inventory_service.py, order_service.py, reservation_service.py)
│   ├── utils/ (datetime_utils.py)
│   └── workers/ (celery_app.py, expiry_tasks.py)
├── alembic/ (env.py, script.py.mako, versions/0001_initial_schema.py)
├── docs/ (DESIGN.md, ARCHITECTURE.md, API.md, TESTING.md, SUBMISSION.md)
├── reports/ (.gitkeep)
├── screenshots/ (.gitkeep)
├── scripts/ (seed_data.py, demo_concurrency.py)
├── tests/
│   ├── conftest.py
│   ├── unit/ (test_translator.py, test_validation.py, test_reservation_rules.py)
│   ├── integration/ (test_inventory_api.py, test_order_api.py, test_reservation_api.py,
│   │                 test_concurrency.py, test_expiration.py, test_idempotency.py,
│   │                 test_localization.py, test_transactions.py)
│   └── e2e/ (test_worker_expiry.py)
├── .github/workflows/ci.yml
├── .env.example
├── .gitignore
├── .dockerignore
├── alembic.ini
├── Dockerfile
├── docker-compose.yml
├── docker-compose.test.yml
├── requirements.txt
├── requirements-dev.txt
├── pyproject.toml
├── pytest.ini
└── README.md
```

---

## 9. Prerequisites

- **Docker & Docker Compose** (recommended — runs Python 3.12, PostgreSQL 16, Redis 7, Celery Worker, and Celery Beat with zero host setup)
- For manual local execution: Python 3.12+, PostgreSQL 16+, Redis 7+

## 10. Environment Configuration

Copy `.env.example` to `.env` and adjust credentials as needed (never commit `.env`):

```bash
cp .env.example .env
```

Key environment variables:

```env
APP_NAME=Inventory Reservation Engine
APP_ENV=development
APP_DEBUG=false
LOG_LEVEL=INFO

POSTGRES_DB=inventory_db
POSTGRES_USER=inventory_user
POSTGRES_PASSWORD=change_me

DATABASE_URL=postgresql+psycopg://inventory_user:change_me@postgres:5432/inventory_db
REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/0

RESERVATION_TTL_SECONDS=900
EXPIRY_SCAN_INTERVAL_SECONDS=30
EXPIRY_BATCH_SIZE=100

DEFAULT_LANGUAGE=en
SUPPORTED_LANGUAGES=en,hi,gu
```

> **Host-based local Python:** Replace `@postgres:5432` with `@localhost:5432` and `redis://redis:6379/0` with `redis://localhost:6379/0`. If port `8000` is occupied on your host, set `API_PORT=18000` before starting Compose.

---

## 11. Docker Installation & Execution (Recommended)

```bash
docker compose up --build -d
docker compose ps
docker compose logs -f api
docker compose logs -f celery-worker
```

Stop services:

```bash
docker compose down
```

The `migrate` service automatically runs `alembic upgrade head` before `api`, `celery-worker`, and `celery-beat` start.

## 12. Manual Local Installation

```bash
python3.12 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
```

Start PostgreSQL and Redis, export `.env` variables using `localhost`, then run:

```bash
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

In separate terminals:

```bash
celery -A app.workers.celery_app:celery_app worker --loglevel=INFO --concurrency=2
celery -A app.workers.celery_app:celery_app beat --loglevel=INFO --schedule=/tmp/celerybeat-schedule
```

---

## 13. Database Migrations & Seed Data

Apply migrations:

```bash
alembic upgrade head
```

Seed sample corporate law firm inventory (`LEG-001` through `LEG-006`, idempotent):

```bash
docker compose exec api python scripts/seed_data.py
```

Running it a second time safely skips existing SKUs (`0 inserted, 6 already present.`).

---

## 14. API Endpoint Reference

Full contract details are in [docs/API.md](docs/API.md).

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | Process liveness probe |
| `GET` | `/ready` | PostgreSQL + Redis readiness probe |
| `POST` | `/api/v1/inventory` | Create inventory item |
| `GET` | `/api/v1/inventory` | List/search inventory (`page`, `page_size`, `search`, `category`) |
| `GET` | `/api/v1/inventory/{id}` | Retrieve inventory item |
| `PATCH` | `/api/v1/inventory/{id}` | Update inventory details |
| `POST` | `/api/v1/inventory/{id}/adjust-stock` | Adjust `total_stock` safely (`delta` or `total_stock`) |
| `POST` | `/api/v1/orders` | Create employee order (`PENDING`) |
| `GET` | `/api/v1/orders` | List orders (`page`, `page_size`, `status`, `employee_reference`) |
| `GET` | `/api/v1/orders/{id}` | Retrieve order |
| `POST` | `/api/v1/reservations` | Reserve stock (`Idempotency-Key` required) |
| `GET` | `/api/v1/reservations` | List reservations (`page`, `page_size`, `status`, `inventory_id`, `order_id`) |
| `GET` | `/api/v1/reservations/{id}` | Retrieve reservation |
| `POST` | `/api/v1/reservations/{id}/confirm` | Confirm active unexpired reservation |
| `POST` | `/api/v1/reservations/{id}/cancel` | Cancel active unexpired reservation |

## 15. Swagger Documentation

- **Swagger UI:** `http://localhost:8000/docs`
- **ReDoc:** `http://localhost:8000/redoc`

---

## 16. Reservation Workflow Example

```bash
# 1. Create inventory
curl -X POST http://localhost:8000/api/v1/inventory \
  -H "Content-Type: application/json" \
  -d '{"sku":"LEG-LAP-1","name":"Office Laptop","category":"Equipment","total_stock":10}'

# 2. Create order
curl -X POST http://localhost:8000/api/v1/orders \
  -H "Content-Type: application/json" \
  -d '{"order_reference":"ORD-2026-0001","employee_reference":"EMP-LEGAL-01"}'

# 3. Reserve stock (with Idempotency-Key)
curl -X POST http://localhost:8000/api/v1/reservations \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: idem-ord-2026-0001" \
  -d '{"inventory_id":"<INVENTORY_UUID>","order_id":"<ORDER_UUID>","quantity":3}'

# 4. Confirm (or cancel) reservation
curl -X POST http://localhost:8000/api/v1/reservations/<RESERVATION_UUID>/confirm
```

## 17. Concurrency-Safe Locking

All stock-mutating workflows execute inside isolated synchronous SQLAlchemy transactions at `READ COMMITTED` isolation using explicit PostgreSQL row-level locking (`SELECT ... FOR UPDATE` with `populate_existing=True`).

Every multi-row operation acquires locks in one canonical order to prevent deadlocks:

```text
Inventory -> Order -> Reservation
```

Database constraints (`CHECK (reserved_stock <= total_stock)`, `UNIQUE (order_id)`, `UNIQUE (idempotency_key)`) provide a final safety net, and residual PostgreSQL deadlocks (`40P01`) or serialization failures (`40001`) are retried with bounded exponential backoff and jitter.

## 18. Automatic Expiration

- **Default TTL:** `900` seconds (15 minutes)
- **Scan interval:** `30` seconds via Celery Beat task `release_expired_reservations`
- **Batch safety:** Non-locking candidate ID query (`status = 'ACTIVE' AND expires_at <= now()`), followed by an independent session/transaction per reservation using canonical lock ordering.
- **Eager deadline enforcement:** If `confirm` or `cancel` encounters an overdue `ACTIVE` reservation, it commits the `EXPIRED` transition and stock release **before** returning `409 RESERVATION_EXPIRED`.

## 19. Localization Examples

```bash
# English (default)
curl -H "Accept-Language: en" http://localhost:8000/api/v1/inventory

# Hindi
curl -H "Accept-Language: hi-IN" http://localhost:8000/api/v1/inventory

# Gujarati
curl -H "Accept-Language: gu-IN" http://localhost:8000/api/v1/inventory
```

Unsupported languages (for example `fr-FR`) gracefully fall back to English and return `Content-Language: en`.

---

## 20. Automated Testing

See [docs/TESTING.md](docs/TESTING.md) for full setup instructions.

```bash
docker compose -f docker-compose.test.yml up -d postgres-test redis-test celery-worker-test

pytest -v
pytest -v tests/integration/test_concurrency.py
pytest --cov=app --cov-report=term-missing
pytest --junitxml=reports/test-results.xml
pytest --html=reports/test-report.html --self-contained-html
```

## 21. Live Concurrency Demonstration

```bash
python scripts/demo_concurrency.py --base-url http://localhost:8000 --stock 20 --requests 50 --workers 15
```

---

## 22. Actual Verified Test Results

Executed inside Python 3.12 (`python:3.12-slim`) against live **PostgreSQL 16**, **Redis 7**, and **Celery 5.4.0 worker** containers:

| Check | Actual Result |
|---|---|
| `ruff check app tests scripts` | All checks passed (0 errors) |
| `ruff format --check app tests scripts` | 61 files formatted cleanly |
| `pytest -v` (unit + integration + concurrency A–G + e2e worker) | **75 passed, 0 failed** (100.91s) |
| Code coverage (`pytest --cov=app`) | **87.76%** (exceeds 85.0% threshold) |
| Generated reports | `reports/test-results.xml`, `reports/test-report.html`, `reports/coverage.xml` |
| Alembic migration (`0001_initial_schema`) | Applied cleanly on PostgreSQL 16 |
| Idempotent seed (`scripts/seed_data.py`) | Run 1: `6 inserted, 0 skipped`; Run 2: `0 inserted, 6 skipped` |
| `/health`, `/ready`, `/docs` | All HTTP `200` (`database: up`, `redis: up`) |
| Localization (`Accept-Language: gu`, `hi`) | Verified `Content-Language` headers and UTF-8 localized payloads |

### Live HTTP Concurrency Demo Output (`scripts/demo_concurrency.py`)

```text
SKU:                     DEMO-9C52D1D29E
Initial stock:           20
Concurrent requests:     50 (qty=1, workers=15)
Successful reservations: 20
Insufficient stock:      30
Unexpected failures:     0
Final reserved stock:    20
Final available stock:   0
Oversold quantity:       0
PASS: Zero overselling verified.
```

---

## 23. Error Handling

All responses follow a consistent JSON envelope (`success`, `code`, `message`, `data` / `details`). Domain exceptions carry stable machine-readable codes independent of language (`INSUFFICIENT_STOCK`, `IDEMPOTENCY_CONFLICT`, `DUPLICATE_ORDER`, `RESERVATION_EXPIRED`, etc.). SQL queries, credentials, and stack traces are never exposed to clients.

## 24. Technical Trade-Offs

Full analysis is documented in [docs/DESIGN.md](docs/DESIGN.md#7-technical-trade-offs):

- **Pessimistic locking vs. optimistic versioning:** Chosen for predictable serialization under high contention without retry storms.
- **`READ COMMITTED` + explicit `FOR UPDATE`:** Avoids stale reads and high `SERIALIZABLE` abort rates while enforcing uniqueness via constraints.
- **Periodic Celery scans vs. delayed per-row tasks:** Resilient to Redis restarts; missed ticks recover all overdue rows automatically.

## 25. Known Limitations & Future Improvements

- **Auth & security hardening:** Authentication (OAuth2/OIDC), RBAC, TLS termination, rate limiting, and immutable audit logs are out of scope for this internship assignment and must be added before real corporate deployment.
- **Single reservation per order:** Version 1 enforces one reservation per order (`UNIQUE(order_id)`). Future work can add an `order_items` table and lock inventory rows in ascending UUID order for multi-item reservations.
- **Eventual expiry reclamation window:** Logical expiration is enforced instantly on confirm/cancel; idle overdue stock is reclaimed on the next Celery Beat tick (`<= EXPIRY_SCAN_INTERVAL_SECONDS`).

---

## 26. Internship Requirement Compliance Checklist

- [x] Design note (`docs/DESIGN.md`) authored before application code
- [x] Clean, modular layered architecture with meaningful names & error handling
- [x] Concurrency-safe reservation engine using PostgreSQL `SELECT ... FOR UPDATE`
- [x] Strict canonical lock ordering (`Inventory -> Order -> Reservation`)
- [x] Automatic reservation expiry background job (`release_expired_reservations`)
- [x] Real multi-threaded PostgreSQL parallel order tests (Tests A–G, zero SQLite/mocking)
- [x] Idempotency via `Idempotency-Key` header + payload hash verification
- [x] English (`en`), Hindi (`hi`), and Gujarati (`gu`) localization with zero hard-coded messages
- [x] Automated unit, integration, concurrency, transaction rollback, and e2e Celery tests (75 passed, 87.76% coverage)
- [x] Docker, Docker Compose, isolated test Compose, and GitHub Actions CI
- [x] Swagger UI (`/docs`) and ReDoc (`/redoc`)
- [x] GitHub submission guide ([docs/SUBMISSION.md](docs/SUBMISSION.md)) and real report generation instructions

---

## 27. Author

- **GitHub:** `https://github.com/siddhipatel15`
- **Repository:** `https://github.com/siddhipatel15/Inventory-Reservation-Engine-Legal`
