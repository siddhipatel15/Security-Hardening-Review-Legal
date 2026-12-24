# Changelog

## [2.0.0] — 2026-12-24 (LexShield Security Hardening)

### Security Fixes
- **LEX-001 (Critical)**: Implemented Argon2id user accounts, short-lived signed JWT authentication (`PyJWT`), JTI revocation via Redis, and deny-by-default RBAC across all business endpoints.
- **LEX-002 (High)**: Enforced server-side ownership binding (`owner_user_id`) on orders/reservations and scoped idempotency keys to `(owner_user_id, idempotency_key)` with Alembic expand-and-contract migration `0002_security_hardening`.
- **LEX-003 (High)**: Added `SecurityHeadersMiddleware`, explicit non-wildcard credentialed CORS policy, production OpenAPI/Swagger gating, and `APP_DEBUG=false` invariant.
- **LEX-004 (High)**: Isolated Docker networks (`frontend`, `app`, `data`, `monitoring`), added Redis authentication + AOF persistence, added Nginx reverse proxy & TLS production config, dropped Linux capabilities, and set `read_only`/`no-new-privileges`/resource limits.
- **LEX-005 (High)**: Removed default credential fallbacks from production Compose and added fail-fast Pydantic secret validation rejecting weak/placeholder values in staging/production.
- **LEX-006 (Medium)**: Added Redis atomic Lua-script rate limiting (per-IP & per-account login throttling, general API limits, `429 Retry-After`, fail-closed on Redis outage).
- **LEX-007 (Medium)**: Upgraded `python-dotenv` from `1.0.1` to `1.2.2` to remediate `CVE-2026-28684` (`PYSEC-2026-2270` / `GHSA-mf9w-mj56-hr94`).
- **LEX-008 (Medium)**: Added strict regex + length validation for `X-Request-ID` headers and escaped SQL `ILIKE` metacharacters (`\`, `%`, `_`) in `InventoryRepository.list_items`.
- **LEX-009 (Medium)**: Added persistent `audit_logs` table, admin-only query endpoint, structured log secret redaction filter, Prometheus metrics (`/metrics`), Grafana dashboards, and Alertmanager rules.
- **LEX-010 (Medium)**: Added PostgreSQL `connect_timeout` and `statement_timeout`, least-privilege runtime DB role init script (`scripts/db_init.sql`), and fail-closed revocation/rate-limit handling.
- **LEX-011 (Low)**: Upgraded `Dockerfile` to multi-stage `python:3.12.8-slim` with pinned `pip`, added SHA-pinned GitHub Actions (`ci.yml`, `security.yml`, `build.yml`, `deploy.yml`), Dependabot, and CycloneDX SBOM generation.

## [1.0.0] — 2026-12-22 (Immutable Baseline — `baseline-v1.0.0`)
- Unmodified snapshot of `T1 Inventory Reservation Engine — Legal`.
