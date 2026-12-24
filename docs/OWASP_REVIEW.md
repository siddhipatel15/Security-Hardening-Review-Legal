# OWASP Top 10:2025 Security Assessment — LexShield

Reference: <https://owasp.org/Top10/2025/>  
Baseline Commit: `87bc6a8485e58656fcbfe0571663a63274752373` (`baseline-v1.0.0`)

## Summary Matrix

| Category | Title | Assessment Status (Baseline) | Confirmed Findings | Planned / Implemented Remediation |
|---|---|---|---|---|
| **A01:2025** | Broken Access Control | Finding identified | `LEX-001`, `LEX-002` | JWT auth, RBAC matrix, deny-by-default dependencies, owner binding, scoped idempotency keys |
| **A02:2025** | Security Misconfiguration | Finding identified | `LEX-003`, `LEX-004` | Security headers, strict CORS, prod OpenAPI gating, internal-only DB/Redis, Redis auth, hardened Compose |
| **A03:2025** | Software Supply Chain Failures | Finding identified | `LEX-007` | Pinned Docker base digest, pinned pip, SHA-pinned GH Actions, `security.yml`, CycloneDX SBOM, `pip-audit` upgrades |
| **A04:2025** | Cryptographic Failures | Finding identified | `LEX-005` | Argon2id password hashing, HS256 JWT with strong validated secrets, reject defaults in prod, TLS docs |
| **A05:2025** | Injection | Finding identified | `LEX-008` | SQLAlchemy parameterized queries verified (no SQLi observed); escaped `ILIKE` wildcards; strict `X-Request-ID` validation |
| **A06:2025** | Insecure Design | Finding identified | `LEX-006` | Threat modeling, Redis distributed rate limiting, Nginx body/rate limits, resource limits, separation of roles |
| **A07:2025** | Authentication Failures | Finding identified | `LEX-001`, `LEX-006` | Login endpoint w/ Argon2id, generic errors, short-lived JWT + revocation JTI blocklist, brute-force throttling |
| **A08:2025** | Software or Data Integrity Failures | Finding identified | `LEX-007` | JSON-only Celery serialization (positive); immutable image tags/digests, SHA-pinned CI actions, audit trail integrity |
| **A09:2025** | Security Logging and Alerting Failures | Finding identified | `LEX-009` | Persistent `audit_logs` table, secret/PII log redaction filter, Prometheus metrics, Grafana dashboards, Alertmanager |
| **A10:2025** | Mishandling of Exceptional Conditions | Finding identified | `LEX-010` | Bounded DB `statement_timeout`, fail-closed auth/rate-limit on Redis outage, safe rollback & correlation IDs |

> Note: Categories are **never** marked "secure" merely because a scanner returned zero alerts. Manual code inspection, architecture review, and regression tests back every status above.

## Category-by-Category Review

### A01:2025 — Broken Access Control
- **Scope**: `app/api/v1/inventory.py`, `app/api/v1/orders.py`, `app/api/v1/reservations.py`, `app/services/*`, `app/repositories/*`.
- **Method**: Manual route-by-route review of authentication dependencies, RBAC, and object ownership checks.
- **Findings**: `LEX-001` (zero auth/RBAC on all business endpoints), `LEX-002` (unverified `employee_reference` filtering and global `idempotency_key` replay across users).
- **Existing Controls**: UUID primary keys and strict state-transition rules.
- **Status**: Remediated and verified (see `docs/REMEDIATION_REPORT.md` & `tests/security/regression/`).

### A02:2025 — Security Misconfiguration
- **Scope**: `app/main.py`, `app/core/config.py`, `Dockerfile`, `docker-compose.yml`, `docker-compose.test.yml`, `.env.example`.
- **Method**: Manual configuration and container/network audit.
- **Findings**: `LEX-003` (missing security headers, missing CORS rules, unconditional `/docs` & `/redoc`, unguarded `app_debug`), `LEX-004` (exposed `5432`/`6379` ports, unauthenticated Redis, weak `change_me` fallback, no resource limits or `no-new-privileges`).
- **Existing Controls**: `appuser` non-root user in `Dockerfile`.
- **Status**: Remediated and verified (see `docs/REMEDIATION_REPORT.md` & `tests/security/regression/`).

### A03:2025 — Software Supply Chain Failures
- **Scope**: `requirements.txt`, `requirements-dev.txt`, `Dockerfile`, `.github/workflows/ci.yml`.
- **Method**: Manifest inspection, base image review, workflow review, and `pip-audit` (captured in `reports/before/pip-audit.json`).
- **Findings**: `LEX-007` (unpinned `python:3.12-slim` digest, `pip install --upgrade pip` without version pin, mutable GH Action tags `@v4`/`@v5`, missing `permissions:`, missing security scan CI/SBOM). Any CVEs from `pip-audit` are appended in `SECURITY_FINDINGS.md`.
- **Existing Controls**: Exact version pins (`==`) in `requirements.txt` and `requirements-dev.txt`.
- **Status**: Remediated and verified (see `docs/REMEDIATION_REPORT.md` & `tests/security/regression/`).

### A04:2025 — Cryptographic Failures
- **Scope**: `app/core/config.py`, `.env.example`, `docker-compose.yml`, `app/services/reservation_service.py`.
- **Method**: Secret management, credential defaults, hashing, and token-handling review.
- **Findings**: `LEX-005` (hard-coded `change_me` default credentials in Compose/`.env.example`, no startup rejection of insecure defaults, missing password hashing & JWT key infrastructure).
- **Existing Controls**: SHA-256 used strictly for canonical idempotency request fingerprinting (not password hashing).
- **Status**: Remediated and verified (see `docs/REMEDIATION_REPORT.md` & `tests/security/regression/`).

### A05:2025 — Injection
- **Scope**: All repositories (`inventory_repository.py`, `order_repository.py`, `reservation_repository.py`), `app/middleware/request_id.py`, `app/core/database.py`, `app/i18n/translator.py`.
- **Method**: Manual sink inspection and Bandit static analysis.
- **Findings**: No SQL injection, shell injection, or unsafe `eval`/`pickle` observed. `LEX-008` covers unvalidated `X-Request-ID` header (CRLF/log injection risk) and unescaped SQL `ILIKE` wildcards (`%`, `_`, `\`) in `InventoryRepository.list_items`.
- **Existing Controls**: SQLAlchemy 2.x parameterized ORM queries; `text("SELECT 1")` static literal probe only; Pydantic v2 validation.
- **Status**: Remediated and verified (see `test_lex_008.py`).

### A06:2025 — Insecure Design
- **Scope**: System architecture, rate limiting, abuse prevention, resource bounds, and horizontal scalability.
- **Method**: Architecture and STRIDE threat-model review.
- **Findings**: `LEX-006` (no rate limiting/brute-force controls, single API instance without reverse proxy, no container resource limits).
- **Existing Controls**: Strong transactional design (`SELECT ... FOR UPDATE`, canonical lock ordering, idempotency keys, batch expiry).
- **Status**: Remediated and verified (see `docs/REMEDIATION_REPORT.md` & `tests/security/regression/`).

### A07:2025 — Authentication Failures
- **Scope**: Identity lifecycle, session/token handling, login throttling.
- **Method**: Code review of entry points and dependencies.
- **Findings**: Covered under `LEX-001` (missing authentication altogether) and `LEX-006` (missing login throttling/lockout).
- **Status**: Remediated and verified (see `docs/REMEDIATION_REPORT.md` & `tests/security/regression/`).

### A08:2025 — Software or Data Integrity Failures
- **Scope**: Celery serialization, CI/CD workflow integrity, Docker builds, database constraints, audit trail.
- **Method**: Manual review of `celery_app.py`, `alembic/`, `Dockerfile`, `.github/workflows/ci.yml`.
- **Findings**: Covered under `LEX-007` (mutable CI actions, unpinned image build, missing release image digest/provenance) and `LEX-009` (no immutable audit records).
- **Existing Controls**: Celery explicitly restricts `accept_content=["json"]` and `task_serializer="json"`; Alembic enforces `CHECK`, `UNIQUE`, and `ON DELETE RESTRICT` FK constraints.
- **Status**: Remediated and verified (see `docs/REMEDIATION_REPORT.md` & `tests/security/regression/`).

### A09:2025 — Security Logging and Alerting Failures
- **Scope**: `app/core/logging.py`, `app/core/error_handlers.py`, monitoring stack.
- **Method**: Logging, redaction, metrics, and alerting inspection.
- **Findings**: `LEX-009` (no persistent `audit_logs` table, no log redaction filter while `exc_info=exc` logs full tracebacks, no Prometheus metrics, no Grafana dashboards, no Alertmanager rules).
- **Existing Controls**: Structured JSON formatter with UTC timestamps and `request_id` correlation.
- **Status**: Remediated and verified (see `docs/REMEDIATION_REPORT.md` & `tests/security/regression/`).

### A10:2025 — Mishandling of Exceptional Conditions
- **Scope**: `app/core/database.py`, `app/core/config.py`, `app/core/error_handlers.py`, `app/api/v1/health.py`, `docker-compose.yml`.
- **Method**: Timeout, rollback, failure-mode, and least-privilege review.
- **Findings**: `LEX-010` (missing bounded PostgreSQL `connect_timeout` / `statement_timeout`, single owner DB role used by runtime API, missing fail-closed behavior for Redis outage during auth/rate-limiting).
- **Existing Controls**: Explicit `session.rollback()` in `get_db()` and service error paths; generic localized error responses; bounded `socket_timeout=2` on Redis `/ready` probe.
- **Status**: Remediated and verified (see `docs/REMEDIATION_REPORT.md` & `tests/security/regression/`).
