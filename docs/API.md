# API Reference — Inventory Reservation Engine (Legal)

Interactive OpenAPI documentation is available while the API is running:

- **Swagger UI:** `http://localhost:8000/docs`
- **ReDoc:** `http://localhost:8000/redoc`

## Common Headers

| Header | Direction | Description |
|---|---|---|
| `Accept-Language` | Request | Optional language preference (`en`, `hi`, `gu`, regional variants like `hi-IN`, `gu-IN`, `en-US`, quality values `q=`). Defaults to `en`. |
| `Content-Language` | Response | Resolved response language (`en`, `hi`, or `gu`). |
| `Idempotency-Key` | Request | **Required** on `POST /api/v1/reservations`. Ensures duplicate requests return the same reservation. |
| `X-Request-ID` | Request / Response | Optional correlation ID echoed in responses and structured logs. |

## Response Envelopes

### Success

```json
{
  "success": true,
  "code": "RESERVATION_CREATED",
  "message": "Reservation created successfully.",
  "data": {}
}
```

### Error

```json
{
  "success": false,
  "code": "INSUFFICIENT_STOCK",
  "message": "Insufficient stock available. Requested 6, available 3.",
  "details": {
    "requested_quantity": 6,
    "available_quantity": 3
  }
}
```

## Endpoints

### Health

| Method | Path | Success | Description |
|---|---|---|---|
| `GET` | `/health` | `200` | Liveness probe indicating API process is up. |
| `GET` | `/ready` | `200` / `503` | Readiness probe checking PostgreSQL and Redis. |

### Inventory (`/api/v1/inventory`)

| Method | Path | Success | Description |
|---|---|---|---|
| `POST` | `/api/v1/inventory` | `201` | Create an inventory SKU. |
| `GET` | `/api/v1/inventory` | `200` | List/search inventory (`page`, `page_size`, `search`, `category`). |
| `GET` | `/api/v1/inventory/{id}` | `200` | Retrieve an inventory item by UUID. |
| `PATCH` | `/api/v1/inventory/{id}` | `200` | Update `name`, `description`, or `category`. |
| `POST` | `/api/v1/inventory/{id}/adjust-stock` | `200` | Adjust `total_stock` via `delta` OR absolute `total_stock` under `FOR UPDATE` lock. Rejects values below `reserved_stock`. |

### Orders (`/api/v1/orders`)

| Method | Path | Success | Description |
|---|---|---|---|
| `POST` | `/api/v1/orders` | `201` | Create a new employee order in `PENDING` status. |
| `GET` | `/api/v1/orders` | `200` | List orders (`page`, `page_size`, `status`, `employee_reference`). |
| `GET` | `/api/v1/orders/{id}` | `200` | Retrieve an order by UUID. |

### Reservations (`/api/v1/reservations`)

| Method | Path | Success | Description |
|---|---|---|---|
| `POST` | `/api/v1/reservations` | `201` / `200` | Reserve stock atomically (`Idempotency-Key` required). Returns `200` on identical idempotent replay, `409` on payload mismatch or insufficient stock. |
| `GET` | `/api/v1/reservations` | `200` | List reservations (`page`, `page_size`, `status`, `inventory_id`, `order_id`). |
| `GET` | `/api/v1/reservations/{id}` | `200` | Retrieve a reservation by UUID. |
| `POST` | `/api/v1/reservations/{id}/confirm` | `200` | Confirm an active unexpired reservation (`ACTIVE -> CONFIRMED`). Idempotent on repeat. |
| `POST` | `/api/v1/reservations/{id}/cancel` | `200` | Cancel an active unexpired reservation (`ACTIVE -> CANCELLED`). Idempotent on repeat. |

## Idempotency Behavior

| Case | HTTP Status | Code |
|---|---|---|
| Same `Idempotency-Key` + identical `{inventory_id, order_id, quantity}` | `200` | `RESERVATION_REPLAYED` |
| Same `Idempotency-Key` + different payload | `409` | `IDEMPOTENCY_CONFLICT` |
| Different `Idempotency-Key` + same `order_id` | `409` | `DUPLICATE_ORDER` |
| Missing `Idempotency-Key` header | `422` | `VALIDATION_ERROR` |
| Repeated confirm on `CONFIRMED` | `200` | `RESERVATION_ALREADY_CONFIRMED` |
| Repeated cancel on `CANCELLED` | `200` | `RESERVATION_ALREADY_CANCELLED` |

## HTTP Status Codes

| Status | Meaning |
|---|---|
| `200` | Successful retrieval, update, idempotent replay, confirmation, or cancellation |
| `201` | Resource created |
| `400` | Invalid business input (e.g., negative target stock delta) |
| `404` | Inventory, order, or reservation not found |
| `409` | Insufficient stock, duplicate SKU/order, idempotency conflict, expired or invalid state |
| `422` | Request schema or missing header validation failure |
| `500` | Unexpected internal error (sanitized, no stack trace) |
| `503` | Database or Redis dependency unavailable |
