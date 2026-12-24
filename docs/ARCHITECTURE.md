# Architecture Guide — Inventory Reservation Engine (Legal)

## Layered Architecture

```mermaid
flowchart TD
    Client["Client / Swagger UI / demo_concurrency.py"] --> ReqID["RequestIDMiddleware (X-Request-ID)"]
    ReqID --> Lang["LanguageMiddleware (Accept-Language -> Content-Language)"]
    Lang --> Routers["API Routers (app/api/v1)"]
    Routers --> Schemas["Pydantic v2 Schemas (app/schemas)"]
    Routers --> Services["Service Layer (app/services)"]
    Services --> Repos["Repository Layer (app/repositories)"]
    Repos --> ORM["SQLAlchemy 2.x Models (app/models)"]
    ORM --> PG["PostgreSQL 16 (Authoritative Store)"]

    Beat["Celery Beat (Scheduler)"] --> Redis["Redis 7 (Message Broker)"]
    Redis --> Worker["Celery Worker (app/workers)"]
    Worker --> Services

    I18n["Translator (app/i18n)"] -.-> Lang
    I18n -.-> Routers
    I18n -.-> Errors["Error Handlers (app/core/error_handlers.py)"]
```

## Module Responsibilities

| Package | Responsibility |
|---|---|
| `app/main.py` | FastAPI app factory, OpenAPI metadata, middleware, router mounting |
| `app/core/` | Settings validation, SQLAlchemy engine/session lifecycle, typed exceptions, error handlers, structured JSON logging, DI providers |
| `app/middleware/` | Correlation `X-Request-ID` propagation and `Accept-Language` negotiation |
| `app/i18n/` | UTF-8 locale catalogs (`en`, `hi`, `gu`) and centralized translator |
| `app/models/` | Declarative ORM models, enums, check/unique/FK constraints, indexes |
| `app/schemas/` | Request/response Pydantic v2 validation and serialization contracts |
| `app/repositories/` | Pure SQLAlchemy queries including `with_for_update()` locking helpers |
| `app/services/` | Transactional business workflows, lock ordering, idempotency, retry policy |
| `app/api/v1/` | Sync FastAPI route handlers translating domain outputs into `ApiResponse` envelopes |
| `app/workers/` | Celery app, Beat periodic schedule, and `release_expired_reservations` task |
| `alembic/` | Authoritative schema migrations |
| `scripts/` | Idempotent seed script and live HTTP concurrency demonstration |

## Concurrency & Lock Ordering

Every multi-row transaction locks rows strictly in this order to prevent lock-inversion deadlocks:

```text
Inventory -> Order -> Reservation
```

When confirming, cancelling, or expiring by `reservation_id`:
1. Read immutable `(inventory_id, order_id)` without locking.
2. Lock `inventory` (`FOR UPDATE`), then `order` (`FOR UPDATE`), then `reservation` (`FOR UPDATE`).
3. Re-read with `populate_existing=True` and validate `status` and `expires_at` before mutating rows.

PostgreSQL runs at `READ COMMITTED`, ensuring locked reads always observe the most recently committed row state.

## Automatic Expiration Strategy

- **Logical deadline enforcement:** API confirmation and cancellation verify `expires_at <= utc_now()` under locks. If overdue, expiration is committed **before** returning `409 RESERVATION_EXPIRED`.
- **Background reclamation:** Celery Beat enqueues `release_expired_reservations` every `EXPIRY_SCAN_INTERVAL_SECONDS` (default `30` s).
- **Batch safety:** The task fetches up to `EXPIRY_BATCH_SIZE` overdue candidate IDs without locking, then expires each candidate in its own isolated SQLAlchemy session/transaction so one failed row never rolls back other releases.
