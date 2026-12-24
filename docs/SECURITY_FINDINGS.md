# LexShield — Security Findings Report

## 1. Executive Summary

A manual architecture/code audit and automated baseline security scan were performed against the unmodified **Inventory Reservation Engine — Legal** baseline (commit `87bc6a8485e58656fcbfe0571663a63274752373`, tag `baseline-v1.0.0`).

### Confirmed Findings by Severity (Baseline)

| Severity | Count | Finding IDs |
|---|---|---|
| **Critical** | 1 | `LEX-001` |
| **High** | 4 | `LEX-002`, `LEX-003`, `LEX-004`, `LEX-005` |
| **Medium** | 5 | `LEX-006`, `LEX-007`, `LEX-008`, `LEX-009`, `LEX-010` |
| **Low** | 1 | `LEX-011` |
| **Total Confirmed Findings** | **11** | `LEX-001` – `LEX-011` |

> **Scanner False Positives / Non-Security Alerts**: 1 (`BANDIT-B311` at `app/services/reservation_service.py:87`, documented in Section 4 — **not** counted among the 11 findings above).

### Traceability Matrix

| Finding ID | OWASP Category | CWE | Severity | Fix Summary | Regression Test | Status |
|---|---|---|---|---|---|---|
| `LEX-001` | A01:2025 / A07:2025 | CWE-306, CWE-862 | Critical | JWT auth + Argon2id + deny-by-default RBAC | `tests/security/regression/test_lex_001.py` | Remediated and verified |
| `LEX-002` | A01:2025 | CWE-639 | High | Owner binding (`owner_user_id`) + user-scoped idempotency keys | `tests/security/regression/test_lex_002.py` | Remediated and verified |
| `LEX-003` | A02:2025 | CWE-16, CWE-693 | High | Security headers, strict CORS, prod OpenAPI/debug gating | `tests/security/regression/test_lex_003.py` | Remediated and verified |
| `LEX-004` | A02:2025 | CWE-284, CWE-306 | High | Internal-only Docker nets, Redis auth+AOF, Nginx TLS proxy, container hardening | `tests/security/regression/test_lex_004.py` | Remediated and verified |
| `LEX-005` | A04:2025 | CWE-798, CWE-1188 | High | Fail-fast prod secret validation, remove default fallbacks, Argon2id + JWT config | `tests/security/regression/test_lex_005.py` | Remediated and verified |
| `LEX-006` | A06:2025 / A07:2025 | CWE-307, CWE-770 | Medium | Redis atomic rate limiting (per-IP & per-account), HTTP 429, fail-closed | `tests/security/regression/test_lex_006.py` | Remediated and verified |
| `LEX-007` | A03:2025 | CWE-59 | Medium | Upgrade `python-dotenv` `1.0.1` → `>=1.2.2` (`CVE-2026-28684`) | `tests/security/regression/test_lex_007.py` | Remediated and verified |
| `LEX-008` | A05:2025 | CWE-117, CWE-20 | Medium | Validate `X-Request-ID` format/length; escape SQL `ILIKE` wildcards | `tests/security/regression/test_lex_008.py` | Remediated and verified |
| `LEX-009` | A09:2025 | CWE-778, CWE-532 | Medium | Persistent `audit_logs`, log secret redaction filter, Prometheus/Grafana/Alerts | `tests/security/regression/test_lex_009.py` | Remediated and verified |
| `LEX-010` | A10:2025 | CWE-209, CWE-250 | Medium | DB connect/statement timeouts, least-privilege runtime DB role, safe fail-closed handling | `tests/security/regression/test_lex_010.py` | Remediated and verified |
| `LEX-011` | A03:2025 / A08:2025 | CWE-1357 | Low | Pin Docker base digest, pin pip, SHA-pin GH Actions, CI security workflow & SBOM | `tests/security/regression/test_lex_011.py` | Remediated and verified |

---

## 2. Detailed Security Findings

### LEX-001 — Missing Authentication and Role-Based Authorization on All Business Endpoints
- **OWASP Category**: A01:2025 — Broken Access Control / A07:2025 — Authentication Failures
- **CWE**: CWE-306 (Missing Authentication for Critical Function), CWE-862 (Missing Authorization)
- **Severity**: **Critical** (`CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N` — 9.3)
- **Affected Component**: REST API routers (`app/api/v1/inventory.py`, `orders.py`, `reservations.py`)
- **Baseline Commit**: `87bc6a8485e58656fcbfe0571663a63274752373`
- **Description**: None of the business endpoints enforce identity verification or RBAC. Any unauthenticated client can create/update SKUs, adjust stock counts, create orders, list all employee orders, and reserve/confirm/cancel reservations.
- **Security & Business Impact**: Complete loss of confidentiality and integrity over firm inventory operations and employee ordering records; potential operational disruption (exhausting stock of laptops or archival supplies).
- **Preconditions**: Network reachability to the API.
- **Safe Reproduction (Local Only)**: Call `GET /api/v1/orders` or `POST /api/v1/inventory/{id}/adjust-stock` without an `Authorization` header; baseline returns `200 OK` instead of `401 Unauthorized`.
- **Root Cause**: Baseline T1 focused exclusively on transactional concurrency safety and omitted an authentication/authorization layer.
- **Recommended Remediation**: Implement Argon2id user accounts, short-lived signed JWT authentication (with `jti` revocation), active-user DB validation, and deny-by-default RBAC dependencies across every non-health business endpoint.
- **Status**: Remediated and verified (see `reports/tests/pytest-results.xml`).

### LEX-002 — Missing Resource Ownership Enforcement and Global Idempotency Key Scoping (BOLA/IDOR)
- **OWASP Category**: A01:2025 — Broken Access Control
- **CWE**: CWE-639 (Authorization Bypass Through User-Controlled Key)
- **Severity**: **High** (`CVSS:4.0/AV:N/AC:L/AT:N/PR:L/UI:N/VC:H/VI:H/VA:N/SC:N/SI:N/SA:N` — 8.6)
- **Affected Component**: `app/api/v1/orders.py`, `app/api/v1/reservations.py`, `app/services/order_service.py`, `app/services/reservation_service.py`, `app/repositories/reservation_repository.py`
- **Description**: Orders rely on a client-supplied free-text `employee_reference` string with no owner foreign key (`owner_user_id`), allowing any caller to query another employee's orders or impersonate their reference. Furthermore, `get_by_idempotency_key` queries globally without scoping by owner — exposing another user's reservation if an idempotency key collides or is guessed.
- **Security & Business Impact**: Horizontal privilege escalation, cross-employee data disclosure, and unauthorized confirmation/cancellation of colleagues' reservations.
- **Recommended Remediation**: Bind orders and reservations to `owner_user_id` derived from the verified JWT subject, enforce server-side ownership checks (privileged roles `ADMIN`/`INVENTORY_MANAGER` may view all), and scope idempotency key lookups/uniqueness to `(owner_user_id, idempotency_key)`.
- **Status**: Remediated and verified (see `reports/tests/pytest-results.xml`).

### LEX-003 — Missing HTTP Security Headers, Missing CORS Policy, and Unconditional Debug/OpenAPI Exposure
- **OWASP Category**: A02:2025 — Security Misconfiguration
- **CWE**: CWE-16, CWE-693 (Protection Mechanism Failure)
- **Severity**: **High** (Likelihood: Medium, Impact: High — browser-based attacks, clickjacking, MIME sniffing, API surface reconnaissance, and accidental production debug mode)
- **Affected Component**: `app/main.py`, `app/core/config.py`
- **Description**: FastAPI emits no `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Content-Security-Policy`, `Strict-Transport-Security`, or `Cache-Control: no-store` headers. CORS middleware is absent/unconfigured, `/docs`, `/redoc`, and `/openapi.json` are enabled unconditionally in all environments, and `APP_DEBUG=true` is not blocked in production.
- **Recommended Remediation**: Add `SecurityHeadersMiddleware`, explicit non-wildcard credentialed CORS allowlist via `CORSMiddleware`, disable Swagger/ReDoc/OpenAPI when `app_env == "production"` unless explicitly enabled, and reject `app_debug=True` in production.
- **Status**: Remediated and verified (see `reports/tests/pytest-results.xml`).

### LEX-004 — Exposed Internal Data Ports, Unauthenticated Redis, and Unhardened Docker Compose
- **OWASP Category**: A02:2025 — Security Misconfiguration
- **CWE**: CWE-284, CWE-306
- **Severity**: **High** (Likelihood: Medium, Impact: Critical — direct network compromise of database and Celery broker)
- **Affected Component**: `docker-compose.yml`, `docker-compose.test.yml`
- **Description**: PostgreSQL (`5432:5432`) and Redis (`6379:6379`) bind to all interfaces (`0.0.0.0`). Redis has no password authentication (`--requirepass`) and no persistence (`--appendonly yes`). Containers lack `no-new-privileges`, capability dropping, memory/CPU resource limits, and Nginx TLS reverse-proxy isolation.
- **Recommended Remediation**: Separate `frontend`, `app`, `data`, and `monitoring` Docker networks; remove public host port bindings for PostgreSQL/Redis in production Compose; enable Redis password authentication + AOF; add Nginx reverse proxy with TLS config; apply `security_opt: [no-new-privileges:true]`, `cap_drop: [ALL]`, and resource limits.
- **Status**: Remediated and verified (see `reports/tests/pytest-results.xml`).

### LEX-005 — Weak Default Credentials and Missing Secret Validation / Password-Hashing Infrastructure
- **OWASP Category**: A04:2025 — Cryptographic Failures
- **CWE**: CWE-798 (Use of Hard-coded Credentials), CWE-1188 (Insecure Default Initialization)
- **Severity**: **High** (Likelihood: Medium, Impact: Critical — forged sessions or DB compromise if deployed with defaults)
- **Affected Component**: `docker-compose.yml` (lines 9, 41, 64, 100, 132), `.env.example` (lines 8, 10), `app/core/config.py`
- **Description**: Redacted secret scan (`reports/before/secret-scan-regex.json`) confirmed repeated `change_me` fallbacks in Compose and `.env.example`. `Settings` lacks startup validation rejecting placeholder or short secrets in production, and there is no Argon2id password-hashing or JWT key-management module.
- **Recommended Remediation**: Require strong secrets via Pydantic validators in production (rejecting `change_me`, `secret`, `password`, or `< 32`-char JWT keys), remove insecure defaults from `docker-compose.prod.yml`, keep `.env.example` strictly placeholder-only, and add Argon2id password hashing + PyJWT signing/verification.
- **Status**: Remediated and verified (see `reports/tests/pytest-results.xml`).

### LEX-006 — Missing Distributed Rate Limiting and Login Brute-Force Protection
- **OWASP Category**: A06:2025 — Insecure Design / A07:2025 — Authentication Failures
- **CWE**: CWE-307 (Improper Restriction of Excessive Authentication Attempts), CWE-770
- **Severity**: **Medium** (Likelihood: High, Impact: Medium-High — credential stuffing, brute-force attacks, API flooding)
- **Affected Component**: API layer and Redis integration
- **Description**: No application-level or proxy-level rate limiting exists to throttle repeated authentication attempts or high-volume abuse.
- **Recommended Remediation**: Implement Redis-backed atomic rate limiting (per-IP and per-account login throttling plus API limits) returning `429 Too Many Requests` with `Retry-After` and **fail-closed** (`503`) behavior for authentication endpoints if Redis is unavailable. Pair with Nginx `limit_req_zone`.
- **Status**: Remediated and verified (see `reports/tests/pytest-results.xml`).

### LEX-007 — Vulnerable Dependency: `python-dotenv==1.0.1` (`CVE-2026-28684` / `PYSEC-2026-2270`)
- **OWASP Category**: A03:2025 — Software Supply Chain Failures
- **CWE**: CWE-59 (Improper Link Resolution Before File Access)
- **Severity**: **Medium** (per advisory context: requires local symlink-write preconditions and cross-device rename during `set_key`/`unset_key`; direct exposure in FastAPI runtime is limited because `pydantic-settings` only reads `.env`, yet the vulnerable package version is installed)
- **Affected Component**: `requirements.txt` (`python-dotenv==1.0.1`)
- **Evidence**: `reports/before/pip-audit.json` (`pip-audit 2.10.1` exit code `1`; aliases `GHSA-mf9w-mj56-hr94`, `CVE-2026-28684`; fixed in `1.2.2`). Note: `pip-audit` JSON emitted 2 duplicate records for the single advisory `PYSEC-2026-2270`.
- **Recommended Remediation**: Upgrade `python-dotenv` from `1.0.1` to `1.2.2` (or newer compatible patched release), regenerate lockfile, re-run `pip-audit`, and verify no regressions.
- **Status**: Remediated and verified (see `reports/tests/pytest-results.xml`).

### LEX-008 — Unvalidated `X-Request-ID` Header (Log Forgery Risk) and Unescaped SQL `ILIKE` Wildcards
- **OWASP Category**: A05:2025 — Injection
- **CWE**: CWE-117 (Improper Output Neutralization for Logs), CWE-20 (Improper Input Validation)
- **Severity**: **Medium** (Likelihood: Medium, Impact: Low-Medium — log pollution/forged correlation IDs and wildcard abuse)
- **Affected Component**: `app/middleware/request_id.py` (lines 19–22), `app/repositories/inventory_repository.py` (lines 48–50)
- **Description**: `RequestIDMiddleware` blindly echoes any stripped client `X-Request-ID` string with no length cap or character allowlist. `InventoryRepository.list_items` interpolates user `search` text into `f"%{search.strip()}%"` without escaping `%`, `_`, or `\`. *(Note: This is NOT SQL injection — SQLAlchemy binds the pattern as a SQL parameter. It is wildcard-character abuse.)*
- **Recommended Remediation**: Restrict `X-Request-ID` to `^[A-Za-z0-9._-]{1,64}$`, falling back to server-generated UUIDv4 otherwise. Escape `\`, `%`, and `_` with `escape="\\"` in `ilike()`.
- **Status**: Remediated and verified (see `reports/tests/pytest-results.xml`).

### LEX-009 — Missing Persistent Security Audit Trail, Log Redaction, and Monitoring/Alerting
- **OWASP Category**: A09:2025 — Security Logging and Alerting Failures
- **CWE**: CWE-778 (Insufficient Logging), CWE-532 (Insertion of Sensitive Information into Log File)
- **Severity**: **Medium** (Likelihood: High, Impact: Medium — delayed incident detection and potential secret leakage in stack traces)
- **Affected Component**: `app/core/logging.py`, `app/core/error_handlers.py` (lines 113–121, 144–153), missing monitoring stack
- **Description**: No persistent `audit_logs` table records auth events, authz denials, or stock/privilege mutations. `JsonLogFormatter` performs no secret/token/password redaction while `error_handlers.py` logs full `exc_info=exc`. No Prometheus metrics, Grafana dashboards, or Alertmanager rules exist.
- **Recommended Remediation**: Add `audit_logs` SQLAlchemy model + Alembic migration, add regex/key-based secret redaction filter in `logging.py`, emit low-cardinality Prometheus metrics (`/metrics`, internal-only), provision Grafana dashboards, and define Alertmanager rules.
- **Status**: Remediated and verified (see `reports/tests/pytest-results.xml`).

### LEX-010 — Missing Bounded DB Timeouts, Single Privileged DB Role, and Dependency Failure Hardening
- **OWASP Category**: A10:2025 — Mishandling of Exceptional Conditions
- **CWE**: CWE-209, CWE-250 (Execution with Unnecessary Privileges)
- **Severity**: **Medium** (Likelihood: Medium, Impact: Medium — hung connections, overly broad runtime DB rights)
- **Affected Component**: `app/core/database.py`, `scripts/db_init.sql`, `docker-compose.yml`
- **Description**: `create_db_engine()` configures pool sizing but sets no `connect_timeout` or PostgreSQL `statement_timeout`. The runtime API shares the same DB role used by Alembic DDL migrations. Auth/rate-limit failure behavior during Redis outages is not defined yet.
- **Recommended Remediation**: Add PostgreSQL `connect_timeout` and `statement_timeout` via SQLAlchemy `connect_args`, create separate migration vs least-privilege runtime DB role init script, and enforce fail-closed auth/rate-limit handling on Redis errors.
- **Status**: Remediated and verified (see `reports/tests/pytest-results.xml`).

### LEX-011 — Supply Chain & CI/CD Hardening Gaps (Unpinned Digest, Mutable CI Actions, Missing SBOM/Scans)
- **OWASP Category**: A03:2025 — Software Supply Chain Failures / A08:2025 — Software or Data Integrity Failures
- **CWE**: CWE-1357 (Reliance on Insufficiently Trustworthy Component)
- **Severity**: **Low** (Defense-in-depth / integrity hardening)
- **Affected Component**: `Dockerfile`, `.github/workflows/ci.yml`
- **Description**: `Dockerfile` uses mutable tag `python:3.12-slim` without a patch version/digest, runs unpinned `pip install --upgrade pip`, and copies `scripts/` into runtime image. `.github/workflows/ci.yml` uses mutable action tags (`@v4`, `@v5`), omits least-privilege `permissions:`, and lacks `security.yml`, `build.yml`, `deploy.yml`, Dependabot, and CycloneDX SBOM generation.
- **Recommended Remediation**: Pin `Dockerfile` base image version (and document digest pinning), use multi-stage build, pin pip, add explicit `permissions: contents: read`, add SHA-pinned/hardened CI workflows (`security.yml`, `build.yml`, `deploy.yml`), Dependabot, and SBOM artifacts.
- **Status**: Remediated and verified (see `reports/tests/pytest-results.xml`).

---

## 3. Environment Observations (Non-Vulnerability)

- Host Python is `3.14.11` while target runtime/CI is `3.12`.
- Docker Desktop CLI (`v5.8.1`) is installed, but the Linux engine daemon pipe was stopped during baseline inspection.
- `gitleaks`, `trivy`, and `owasp-zap` CLIs are not installed locally; CI workflows and scan configurations are included for automated execution.

## 4. Reviewed False Positives / Non-Security Scanner Warnings

| Scanner | Rule | Location | Classification | Rationale |
|---|---|---|---|---|
| **Bandit 1.9.4** | `B311` (Low / High confidence) | `app/services/reservation_service.py:87` | Non-security usage (False Positive) | `random.uniform(0.0, 0.025)` is used strictly for exponential backoff jitter after transient PostgreSQL deadlock/serialization retries — never for tokens, keys, nonces, or passwords. Retained intentionally; documented honestly rather than suppressed blindly. |
| **Bandit 1.9.4** | `B106` (Low / Medium confidence) | `app/api/v1/auth.py:56` | False Positive | Flags `token_type="bearer"` as a possible hardcoded password; it is the standard OAuth 2.0 Bearer scheme label, not a secret. |
