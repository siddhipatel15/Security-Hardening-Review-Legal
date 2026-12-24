# Design Document — Inventory Reservation Engine (Legal)

> **Status:** Complete (authored prior to application implementation)
> **Project:** Inventory Reservation Engine — Legal
> **Stack:** Python 3.12 · FastAPI · PostgreSQL · SQLAlchemy 2.x · Alembic · Redis · Celery · Celery Beat

---

## 1. Problem Statement

A mid-size corporate law firm manages shared physical office and legal assets—legal document folders, office stationery, laptops, printers, legal reference books, archive storage materials, and general office equipment. Employees place orders and temporarily reserve inventory while approval, pickup, or fulfillment is pending.

Without a concurrency-safe reservation engine, three core failure modes arise:

1. **Overselling:** Multiple employees concurrently read the same `available_stock` value (for example, `10` laptops), each conclude that their request (`7` and `6`) can be satisfied, and both commit reservations—resulting in `13` units reserved against only `10` physically in stock.
2. **Race Conditions:** Classic check-then-act sequences performed outside a protected transaction or without row-level locks allow concurrent reads, confirmations, cancellations, expirations, and stock adjustments to interleave and corrupt inventory counts.
3. **Stale Reservations (Inventory Starvation):** Unconfirmed reservations remain indefinitely locked if an employee abandons an order or fails to confirm before a deadline, blocking legitimate colleagues from reserving available stock.

This engine solves all three problems by making **PostgreSQL** the single authoritative source of truth, protecting every stock mutation with **pessimistic row-level locking (`SELECT ... FOR UPDATE`)** in a strict lock ordering, enforcing **database-level integrity constraints**, and executing **idempotent periodic expiration jobs** via Celery Beat, Redis, and Celery workers.

---

## 2. System Objectives

| Objective | How It Is Achieved |
|---|---|
| **Inventory consistency** | `available_stock` is always derived as `total_stock - reserved_stock` (never stored redundantly) and protected by PostgreSQL `CHECK` constraints (`total_stock >= 0`, `reserved_stock >= 0`, `reserved_stock <= total_stock`). |
| **Concurrent request handling** | Every stock-mutating operation runs inside a dedicated synchronous SQLAlchemy transaction using `READ COMMITTED` isolation and explicit `SELECT ... FOR UPDATE` row locks in deterministic order. |
| **Transaction safety** | Atomic commit/rollback boundaries across inventory, order, and reservation updates; no shared sessions across requests or threads; bounded retries for transient deadlocks/serialization errors. |
| **Automatic stock release** | Configurable reservation TTL (`RESERVATION_TTL_SECONDS`, default `900` s) enforced at read/confirm/cancel time by deadline comparison and reclaimed asynchronously by Celery Beat + worker (`release_expired_reservations`). |
| **Idempotency & duplicate protection** | `Idempotency-Key` header persisted with a `UNIQUE` constraint and request payload fingerprint (`payload_hash`); one reservation per order enforced by a `UNIQUE` constraint on `reservations.order_id`. |
| **Localization** | English (`en`), Hindi (`hi`), and Gujarati (`gu`) supported from day one via UTF-8 JSON catalogs, `Accept-Language` negotiation (with quality values and regional variants), fallback to English, and `Content-Language` response headers. Zero hard-coded user-facing strings in business logic. |
| **Maintainability** | Clean separation across API routers, Pydantic schemas, service layer, repository layer, SQLAlchemy models, middleware, i18n, and background workers. |
| **Testability** | Unit tests, PostgreSQL integration tests, real multi-threaded `ThreadPoolExecutor` concurrency tests (no SQLite, no lock mocking), transaction rollback tests, and Celery/Redis end-to-end expiry tests. |

---

## 3. System Architecture

### 3.1 High-Level Component Architecture

```mermaid
flowchart LR
    Client["Client / Swagger UI"] --> MW["Middleware (Request ID + Language)"]
    MW --> API["FastAPI Routers (/api/v1)"]
    API --> Svc["Service Layer"]
    Svc --> Repo["Repository Layer"]
    Repo --> ORM["SQLAlchemy 2.x (Sync Session)"]
    ORM --> PG["PostgreSQL (Authoritative Store)"]

    Beat["Celery Beat (Scheduler)"] --> Redis["Redis (Broker)"]
    Redis --> Worker["Celery Worker"]
    Worker --> Svc

    I18n["Localization Component (en / hi / gu)"] -.-> MW
    I18n -.-> API
    I18n -.-> Err["Centralized Error Handlers"]
    API --> Err
```

**Key architectural boundaries:**

- **PostgreSQL** is the sole authoritative store for inventory, order, and reservation state. Redis is used **only** as the Celery message broker—never for stock counters or locking.
- **Synchronous SQLAlchemy sessions** run inside FastAPI sync route handlers (`def`, not `async def`) so Starlette executes them in its worker threadpool without blocking the asyncio event loop.
- **Background tasks** delegate directly to `ReservationService`, reusing the exact same lock ordering, validation, and transaction semantics as HTTP endpoints.
- **Localization** is a shared cross-cutting component. Domain services raise typed domain exceptions or return stable result codes with translation keys and interpolation parameters; translation happens strictly at the API response boundary.

### 3.2 Scope Decision: One Reservation per Order

Version 1 enforces a **one-reservation-per-order** relationship via a `UNIQUE` constraint on `reservations.order_id`. This keeps order status synchronization (`PENDING → RESERVED → CONFIRMED / CANCELLED / EXPIRED`), lock ordering, and idempotency verification simple and unambiguous.

**Future multi-item extension path:** Introduce an `order_items` table (`id`, `order_id`, `inventory_id`, `quantity`), replace the `UNIQUE(order_id)` constraint on `reservations` with `UNIQUE(order_item_id)`, and lock all referenced inventory rows in ascending UUID order (`ORDER BY id`) before locking the order and reservation rows to guarantee deadlock freedom across multi-item reservations.

---

## 4. Database Design

All tables use **UUID primary keys** and **timezone-aware UTC timestamps (`TIMESTAMPTZ`)**. Schema lifecycle is managed strictly via **Alembic** migrations (never `Base.metadata.create_all()` on startup).

### 4.1 Entity Relationship Diagram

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

### 4.2 Table Definitions, Constraints, and Indexes

#### `inventory`

| Column | Type | Nullable | Default | Constraints |
|---|---|---|---|---|
| `id` | `UUID` | NO | generated UUIDv4 | `PRIMARY KEY` |
| `sku` | `VARCHAR(64)` | NO | — | `UNIQUE` (`uq_inventory_sku`) |
| `name` | `VARCHAR(255)` | NO | — | — |
| `description` | `TEXT` | YES | `NULL` | — |
| `category` | `VARCHAR(100)` | NO | — | Indexed |
| `total_stock` | `INTEGER` | NO | — | `CHECK (total_stock >= 0)` |
| `reserved_stock` | `INTEGER` | NO | `0` | `CHECK (reserved_stock >= 0)` |
| `created_at` | `TIMESTAMPTZ` | NO | `now()` UTC | — |
| `updated_at` | `TIMESTAMPTZ` | NO | `now()` UTC | — |

**Table-level check constraints:**
- `ck_inventory_total_stock_non_negative`: `total_stock >= 0`
- `ck_inventory_reserved_stock_non_negative`: `reserved_stock >= 0`
- `ck_inventory_reserved_lte_total`: `reserved_stock <= total_stock`

**Derived field (not stored):**
```text
available_stock = total_stock - reserved_stock
```

**Indexes:**
- `uq_inventory_sku` (unique index on `sku`)
- `ix_inventory_name` (index on `name` for search)
- `ix_inventory_category` (index on `category` for filtering)

---

#### `orders`

| Column | Type | Nullable | Default | Constraints |
|---|---|---|---|---|
| `id` | `UUID` | NO | generated UUIDv4 | `PRIMARY KEY` |
| `order_reference` | `VARCHAR(100)` | NO | — | `UNIQUE` (`uq_orders_order_reference`) |
| `employee_reference` | `VARCHAR(100)` | NO | — | — |
| `status` | `VARCHAR(20)` | NO | `'PENDING'` | `CHECK (status IN ('PENDING','RESERVED','CONFIRMED','CANCELLED','EXPIRED'))` |
| `created_at` | `TIMESTAMPTZ` | NO | `now()` UTC | — |
| `updated_at` | `TIMESTAMPTZ` | NO | `now()` UTC | — |

**Indexes:**
- `uq_orders_order_reference` (unique index on `order_reference`)
- `ix_orders_status` (index on `status`)
- `ix_orders_employee_reference` (index on `employee_reference`)

---

#### `reservations`

| Column | Type | Nullable | Default | Constraints |
|---|---|---|---|---|
| `id` | `UUID` | NO | generated UUIDv4 | `PRIMARY KEY` |
| `order_id` | `UUID` | NO | — | `FK -> orders.id ON DELETE RESTRICT`, `UNIQUE` (`uq_reservations_order_id`) |
| `inventory_id` | `UUID` | NO | — | `FK -> inventory.id ON DELETE RESTRICT` |
| `quantity` | `INTEGER` | NO | — | `CHECK (quantity > 0)` |
| `status` | `VARCHAR(20)` | NO | `'ACTIVE'` | `CHECK (status IN ('ACTIVE','CONFIRMED','CANCELLED','EXPIRED'))` |
| `idempotency_key` | `VARCHAR(128)` | NO | — | `UNIQUE` (`uq_reservations_idempotency_key`) |
| `request_hash` | `VARCHAR(64)` | NO | — | SHA-256 hex digest of canonical payload (`inventory_id`, `order_id`, `quantity`) |
| `expires_at` | `TIMESTAMPTZ` | NO | — | — |
| `confirmed_at` | `TIMESTAMPTZ` | YES | `NULL` | — |
| `cancelled_at` | `TIMESTAMPTZ` | YES | `NULL` | — |
| `expired_at` | `TIMESTAMPTZ` | YES | `NULL` | — |
| `created_at` | `TIMESTAMPTZ` | NO | `now()` UTC | — |
| `updated_at` | `TIMESTAMPTZ` | NO | `now()` UTC | — |

**Foreign key deletion policy:** `ON DELETE RESTRICT` prevents deleting any inventory item or order referenced by a reservation.

**Indexes:**
- `ix_reservations_status_expires_at` (composite index on `(status, expires_at)` for efficient expiry scans)
- `ix_reservations_inventory_id` (index on `inventory_id`)
- `uq_reservations_order_id` (unique index on `order_id`, enforcing 1 reservation per order)
- `uq_reservations_idempotency_key` (unique index on `idempotency_key`)

### 4.3 Reservation Lifecycle State Machine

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

`CONFIRMED`, `CANCELLED`, and `EXPIRED` are strictly terminal states. No backward or cross-terminal transitions are permitted.

---

## 5. Key Algorithms

### 5.1 Canonical Lock Ordering

To prevent lock-inversion deadlocks across all concurrent API calls and background workers, every transaction that locks multiple rows **must** acquire locks in this exact order:

```text
1. Inventory   (SELECT ... FROM inventory    WHERE id = :inventory_id   FOR UPDATE)
2. Order       (SELECT ... FROM orders       WHERE id = :order_id       FOR UPDATE)
3. Reservation (SELECT ... FROM reservations WHERE id = :reservation_id FOR UPDATE)
```

When an operation begins with only a `reservation_id` (confirm, cancel, expire):
1. Perform a **non-locking** lookup to read `(inventory_id, order_id)`.
2. Acquire locks in canonical order: `Inventory` → `Order` → `Reservation`.
3. Re-read the reservation row under the lock and validate its current `status` and `expires_at` before mutating any state.

Because `inventory_id` and `order_id` on a reservation are immutable, the non-locking pre-read can never become stale with respect to foreign keys.

### 5.2 Inventory Reservation Algorithm

1. Validate request schema (`quantity > 0`, valid UUIDs, non-empty `Idempotency-Key`).
2. Compute `request_hash = SHA-256(canonical_json({inventory_id, order_id, quantity}))`.
3. Begin database transaction (`READ COMMITTED`).
4. Fast idempotency pre-check by `idempotency_key` (non-locking read):
   - If found and `request_hash` matches → return existing reservation (`is_replay = True`).
   - If found and `request_hash` differs → raise `IdempotencyConflict` (HTTP 409).
5. Lock `inventory` row (`FOR UPDATE`). If missing → rollback and raise `InventoryNotFound` (404).
6. Lock `order` row (`FOR UPDATE`). If missing → rollback and raise `OrderNotFound` (404).
7. Re-check existing reservation by `idempotency_key` or `order_id`:
   - If `idempotency_key` exists: compare `request_hash` (return replay if equal, else raise `IdempotencyConflict`).
   - If `order_id` already has a reservation → raise `DuplicateOrder` (HTTP 409).
8. Validate `order.status == PENDING`; otherwise raise `InvalidReservationState` (409).
9. Compute `available_stock = inventory.total_stock - inventory.reserved_stock`.
10. If `quantity > available_stock` → rollback and raise `InsufficientStock` (409) with `{requested_quantity, available_quantity}`.
11. Set `inventory.reserved_stock += quantity`.
12. Create `Reservation` with `status = ACTIVE`, `expires_at = utc_now() + ttl_seconds`, `request_hash`.
13. Update `order.status = RESERVED`.
14. Flush and commit transaction atomically.
15. On `IntegrityError` (concurrent race inserting same `idempotency_key` or `order_id`): rollback immediately, fetch the committed record, apply the same `request_hash` / duplicate-order check, and return the replay or raise the conflict exception.
16. On PostgreSQL deadlock (`40P01`) or serialization error (`40001`): rollback and retry with bounded exponential backoff + jitter.

### 5.3 Confirmation Algorithm

1. Non-locking read of reservation `(inventory_id, order_id)`. If missing → raise `ReservationNotFound` (404).
2. Begin transaction; acquire locks in order `Inventory` → `Order` → `Reservation`.
3. Re-read reservation under lock; capture `now = utc_now()`.
4. State checks:
   - If `status == CONFIRMED` → idempotent replay (return existing confirmed reservation without mutating stock).
   - If `status == EXPIRED` → raise `ReservationExpired` (409).
   - If `status == CANCELLED` → raise `InvalidReservationState` (409).
   - If `status == ACTIVE` and `expires_at <= now`:
     - Perform atomic expiration right now (`reserved_stock -= quantity`, `status = EXPIRED`, `expired_at = now`, `order.status = EXPIRED`).
     - **Commit the expiration transaction** before raising `ReservationExpired` (409) so stock release is never accidentally rolled back!
5. Consume stock atomically:
   - `inventory.total_stock -= reservation.quantity`
   - `inventory.reserved_stock -= reservation.quantity`
   - `reservation.status = CONFIRMED`
   - `reservation.confirmed_at = now`
   - `order.status = CONFIRMED`
6. Commit atomically and return reservation.

### 5.4 Cancellation Algorithm

1. Non-locking read of reservation `(inventory_id, order_id)`. If missing → raise `ReservationNotFound` (404).
2. Begin transaction; acquire locks in order `Inventory` → `Order` → `Reservation`.
3. Re-read reservation under lock; capture `now = utc_now()`.
4. State checks:
   - If `status == CANCELLED` → idempotent replay (return existing cancelled reservation without releasing stock twice).
   - If `status == EXPIRED` → raise `ReservationExpired` (409).
   - If `status == CONFIRMED` → raise `InvalidReservationState` (409).
   - If `status == ACTIVE` and `expires_at <= now`:
     - Apply expiration policy: decrement `reserved_stock`, set `status = EXPIRED`, `expired_at = now`, `order.status = EXPIRED`.
     - **Commit the expiration transaction**, then raise `ReservationExpired` (409).
5. Release stock atomically:
   - `inventory.reserved_stock -= reservation.quantity` (`total_stock` unchanged)
   - `reservation.status = CANCELLED`
   - `reservation.cancelled_at = now`
   - `order.status = CANCELLED`
6. Commit atomically and return reservation.

### 5.5 Expiration Algorithm (Idempotent Single & Batch)

**Single reservation expiration (`expire_reservation_by_id`):**
1. Non-locking read of reservation `(inventory_id, order_id)`. If missing → return `False` (no-op).
2. Begin transaction; acquire locks in order `Inventory` → `Order` → `Reservation`.
3. Re-read reservation under lock; capture `now = utc_now()`.
4. Guard: if `reservation.status != ACTIVE` OR `reservation.expires_at > now` → rollback/no-op, return `False`.
5. Release stock:
   - `inventory.reserved_stock -= reservation.quantity` (`total_stock` unchanged)
   - `reservation.status = EXPIRED`
   - `reservation.expired_at = now`
   - `order.status = EXPIRED`
6. Commit atomically and return `True`.

**Batch expiration (`release_expired_reservations`):**
1. Query up to `EXPIRY_BATCH_SIZE` candidate reservation IDs where `status = 'ACTIVE' AND expires_at <= now`, ordered by `expires_at ASC`. (Candidate ID selection does **not** lock reservation rows, preserving canonical lock ordering.)
2. For each candidate ID, open a **fresh SQLAlchemy session** and call `expire_reservation_by_id(candidate_id)`.
3. Track `processed_count`, `released_count`, and `failed_count`.
4. Commit each reservation independently so one failing row cannot abort release of other overdue reservations.
5. On transient DB error, roll back that session and retry with bounded exponential backoff.
6. Log structured summary metrics (`processed_count`, `released_count`, `failed_count`).

### 5.6 Safe Stock Adjustment Algorithm

1. Validate `new_total_stock` (or delta) produces a non-negative integer.
2. Begin transaction; lock `inventory` row (`FOR UPDATE`).
3. Verify `new_total_stock >= inventory.reserved_stock`. If violated → rollback and raise `InvalidStockAdjustment` / `InsufficientStock` (409).
4. Update `inventory.total_stock = new_total_stock`.
5. Commit atomically.

### 5.7 Duplicate Request & Idempotency Handling

| Scenario | Behavior | HTTP Status |
|---|---|---|
| Same `Idempotency-Key` + identical payload | Return existing reservation (no stock change) | `200 OK` |
| Same `Idempotency-Key` + different payload | Reject conflict | `409 Conflict` |
| Different `Idempotency-Key` + same `order_id` | Reject duplicate order reservation | `409 Conflict` |
| Concurrent identical requests with same key | First inserts; loser hits `IntegrityError`, rolls back, fetches winner, returns replay | `201` / `200` |
| Missing `Idempotency-Key` header | Validation error | `422 Unprocessable Entity` |
| Repeated confirm on `CONFIRMED` reservation | Return existing reservation (no double deduction) | `200 OK` |
| Repeated cancel on `CANCELLED` reservation | Return existing reservation (no double release) | `200 OK` |
| Repeated expire on `EXPIRED` reservation | No-op (no double release) | N/A (worker) |

> **Deadline vs. Physical Release:** Expiration is strictly enforced at the logical deadline (`expires_at <= now_utc`). Confirm/cancel operations never allow acting on an overdue reservation even if the Celery worker has not yet swept it. Physical reclamation of `reserved_stock` for un-touched overdue reservations occurs on the next successful `release_expired_reservations` scan.

---

## 6. Edge Cases

| Edge Case | Mitigation |
|---|---|
| **Insufficient stock** | Checked under `FOR UPDATE` lock on `inventory`; rejected with HTTP 409 (`INSUFFICIENT_STOCK`) and `{requested_quantity, available_quantity}`. |
| **Zero or negative quantities** | Rejected by Pydantic validation (`gt=0`) with HTTP 422, domain guard with `InvalidQuantity`, and PostgreSQL `CHECK (quantity > 0)`. |
| **Invalid inventory/order/reservation identifiers** | Invalid UUID syntax returns 422; unknown valid UUID returns 404 with localized error code. |
| **Duplicate orders** | `order_reference` is `UNIQUE`; duplicate reservation for the same `order_id` is blocked by `UNIQUE(order_id)` and explicit check. |
| **Simultaneous reservation requests** | Serialized per `inventory` row via `SELECT ... FOR UPDATE`; stock cannot go negative. |
| **Reservation expiration during confirmation** | Deadline is re-checked under locks; if `expires_at <= now`, expiration is committed first and `RESERVATION_EXPIRED` (409) is returned. |
| **Simultaneous cancellation and expiration** | Both lock `Inventory → Order → Reservation`; first commits terminal state (`CANCELLED` or `EXPIRED`), second observes terminal state and never releases stock twice. |
| **Worker crashes** | Transactions are uncommitted until complete so PostgreSQL rolls back automatically. Next periodic Beat scan picks up remaining overdue `ACTIVE` rows. |
| **Database transaction failures** | Full transaction rollback inside context manager; API returns safe localized error (`500` or `503`) without exposing SQL, credentials, or stack traces. |
| **Repeated background jobs / multiple workers** | Every candidate is revalidated (`status == ACTIVE AND expires_at <= now`) under locks; second worker sees `EXPIRED` and skips safely. |
| **Unsupported languages** | Negotiator parses `Accept-Language` with quality values (`q=`) and regional variants (`hi-IN → hi`, `gu-IN → gu`, `en-US → en`); unsupported languages fall back to `en` and return `Content-Language: en`. |
| **Database deadlocks** | Prevented structurally by canonical lock order (`Inventory → Order → Reservation`). Any residual `40P01` deadlock triggers rollback and bounded retry with exponential backoff + jitter. |

---

## 7. Technical Trade-Offs

### 7.1 Pessimistic Row-Level Locking vs. Optimistic Versioning

| Aspect | Pessimistic Locking (`SELECT ... FOR UPDATE`) — **Chosen** | Optimistic Versioning (`version` column) |
|---|---|---|
| High-contention correctness (e.g. 200 threads competing for 100 units) | Serializes writers cleanly inside PostgreSQL; zero wasted retries | Causes high retry storms and tail latency under contention |
| Simplicity & auditability | Direct lock-check-mutate flow easy to reason about | Requires retry loops on every caller |
| Throughput under low contention | Slightly higher lock overhead per transaction | Slightly lower overhead without locks |
| Deadlock risk | Requires disciplined lock ordering (enforced here) | Deadlock-free on single row |

For an inventory reservation engine where contention on popular items (such as office laptops or legal reference books) is expected and overselling is unacceptable, **pessimistic row-level locking** provides stronger predictability and avoids retry storms.

### 7.2 Isolation Level: `READ COMMITTED` + Explicit Locking

- **Advantage:** PostgreSQL's default `READ COMMITTED` combined with `SELECT ... FOR UPDATE` always reads the latest committed row version once the lock is acquired, eliminating stale-read anomalies while avoiding the high abort rates of `SERIALIZABLE`.
- **Limitation:** Does not automatically prevent phantom reads on range queries, so uniqueness invariants (`sku`, `order_reference`, `order_id`, `idempotency_key`) are enforced with database `UNIQUE` constraints.

### 7.3 Redis + Celery for Expiration

- **Advantage:** Decouples periodic cleanup from HTTP request latency; survives API restarts; scales horizontally with multiple workers; keeps PostgreSQL authoritative even if Redis is briefly down.
- **Limitation:** Additional infrastructure components (Redis, worker, beat) to operate; small eventual window (`<= EXPIRY_SCAN_INTERVAL_SECONDS`) before idle overdue stock is physically returned (mitigated by eager deadline checks during confirm/cancel).

### 7.4 Periodic Expiry Scans vs. Per-Reservation Delayed Tasks

- **Advantage:** Periodic batch scans are resilient to broker restarts or lost messages—a missed tick automatically recovers all overdue rows on the next scan without needing persistent task scheduling state in Redis.
- **Limitation:** Trades exact-second release latency for durability and operational simplicity.

---

## 8. Security & Production Hardening Note

Authentication, authorization (RBAC/SSO), TLS termination, rate limiting, and audit-log immutability are intentionally outside the scope of this internship assignment. Before deploying this service in a real corporate law firm environment, add OAuth2/OIDC authentication, role-based access control, TLS, network segmentation, secrets management (Vault/KMS), and database backup/PITR policies.
