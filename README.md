# LexShield — Legal Application Security Hardening

**Stage 4 Backend Engineering Internship Capstone** | **OWASP Top 10:2025** | **FastAPI · PostgreSQL · Redis · DevSecOps · Prometheus · Grafana · 10× Capacity Planning**

LexShield is the security-hardened evolution (`v2.0.0`) of the **Inventory Reservation Engine — Legal** (`baseline-v1.0.0`, commit `87bc6a8485e58656fcbfe0571663a63274752373`), built for a mid-size corporate law firm scenario using **synthetic data only**. It preserves the baseline's concurrency-safe `SELECT ... FOR UPDATE` engine and English/Hindi/Gujarati (`en`, `hi`, `gu`) localization while remediating **11 genuine security findings**.

---

## Key Security Improvements

- **Authentication & RBAC (`LEX-001`)**: Argon2id password hashing (offloaded off event loop), timing-equalized login, short-lived PyJWT access tokens (`iss`/`aud`/`exp`/`jti`), Redis JTI revocation, and deny-by-default permissions (`ADMIN`, `INVENTORY_MANAGER`, `LAWYER`, `LEGAL_ASSISTANT`).
- **Ownership & Scoped Idempotency (`LEX-002`)**: Server-side `owner_user_id` binding on orders/reservations and `(owner_user_id, idempotency_key)` uniqueness via Alembic expand-and-contract migration `0002_security_hardening`.
- **Headers, CORS & Prod Gating (`LEX-003`)**: `SecurityHeadersMiddleware`, explicit credentialed CORS allowlist, `APP_DEBUG=false` invariant, and disabled OpenAPI/Swagger UI in production.
- **Network & Container Hardening (`LEX-004`, `LEX-011`)**: Multi-stage non-root `Dockerfile` (`python:3.12.8-slim`, pinned `pip`), internal Docker networks, Redis `--requirepass` + AOF, `cap_drop: ALL`, `read_only`, Nginx TLS 1.3 reverse proxy config, SHA-pinned GitHub Actions, Dependabot, and CycloneDX SBOM.
- **Secrets & Dependency Hygiene (`LEX-005`, `LEX-007`)**: Fail-fast Pydantic production secret validation; upgraded `python-dotenv` (`1.0.1` → `1.2.2`, fixing `CVE-2026-28684`) and `PyJWT` (`2.10.1` → `2.15.1`, fixing 2026 advisories).
- **Rate Limiting & Resilience (`LEX-006`, `LEX-010`)**: Redis atomic Lua-script per-IP & per-account login throttling (`429 Retry-After`, **fail-closed** `503` on outage), PostgreSQL `connect_timeout`/`statement_timeout`, and least-privilege runtime DB role script (`scripts/db_init.sql`).
- **Input Hygiene & Observability (`LEX-008`, `LEX-009`)**: `X-Request-ID` allowlist sanitization, escaped SQL `ILIKE` wildcards, persistent `audit_logs` table, regex/key secret redaction in structured logs, low-cardinality Prometheus `/metrics`, Grafana dashboards, and Alertmanager rules.

---

## Verified Results Summary

| Check | Result | Evidence |
|---|---|---|
| **Confirmed Baseline Findings** | 11 total (1 Critical, 4 High, 5 Medium, 1 Low) — **all remediated** | [docs/SECURITY_FINDINGS.md](docs/SECURITY_FINDINGS.md) |
| **Dependency Scan (`pip-audit`)** | Before: **1 vulnerable package** (`python-dotenv==1.0.1`, `CVE-2026-28684`) → After: **0 vulnerabilities** (20 direct packages) | [reports/before/pip-audit.json](reports/before/pip-audit.json), [reports/after/pip-audit.json](reports/after/pip-audit.json) |
| **Static Scan (`bandit 1.9.4`)** | **0 High, 0 Medium**, 2 Low reviewed false positives (`B311`, `B106`) | [reports/after/bandit.json](reports/after/bandit.json) |
| **Automated Tests (`pytest`)** | **69 passed, 0 failed** (`tests/unit` + `tests/security`) | [reports/tests/pytest-results.xml](reports/tests/pytest-results.xml) |
| **Security Module Coverage** | **91.67%** (`app/security`, `app/middleware`, `config`, `auth`/`users`/`audit` routes) | [reports/tests/coverage-security.xml](reports/tests/coverage-security.xml) |
| **Ruff Linting** | **0 errors** | Terminal verified |
| **Gitleaks (Docker)** | **0 leaks** across `5 commits` (`1.09 MB`) | [reports/after/gitleaks-redacted.json](reports/after/gitleaks-redacted.json) |
| **Live Docker Stack** | **10 containers healthy/Up**, E2E auth/`en`/`hi`/`gu`/revoke/Prometheus **`PASS`** | [reports/deployment/live-verification.md](reports/deployment/live-verification.md) |
| **PostgreSQL Backup/Restore** | SHA-256 `OK`, exact row-count match (`audit_logs=2, inventory=1, users=1`) | [docs/BACKUP_RECOVERY.md](docs/BACKUP_RECOVERY.md) |
| **Locust (Scenario A)** | Captured live Nginx `503` burst throttling (100 users from 1 IP) | [reports/performance/normal/report.html](reports/performance/normal/report.html) |
| **CycloneDX SBOM** | Generated | [reports/security/sbom.cdx.json](reports/security/sbom.cdx.json) |
| **OpenAPI Spec** | 17 paths exported | [docs/openapi.json](docs/openapi.json) |

> **Honest Limitations**: Trivy (`fs` + `image`), OWASP ZAP, and the clean isolated Locust 10× run could not complete locally because Windows `C:` drive hit **`0.01 GB` free** inside Docker Desktop's default WSL2 VHDX (`D:` has `122.61 GB` free). Move Docker Desktop's disk image to `D:` or run `.github/workflows/security.yml` on GitHub Actions. Full details: [docs/REMEDIATION_REPORT.md](docs/REMEDIATION_REPORT.md) and [docs/PERFORMANCE_REPORT.md](docs/PERFORMANCE_REPORT.md).

---

## Architecture

```mermaid
flowchart TD
    U[Authorized Law Firm Users]
    N[Nginx Reverse Proxy and TLS]
    A1[FastAPI Instance 1 - LexShield]
    A2[FastAPI Instance 2 - LexShield]
    W[Celery Worker and Beat]
    DB[(PostgreSQL 16)]
    R[(Redis 7 - Auth + AOF)]
    P[Prometheus]
    AM[Alertmanager]
    G[Grafana]
    CI[GitHub Actions CI/CD]
    REG[Container Registry]

    U --> N
    N --> A1
    N --> A2
    A1 --> DB
    A2 --> DB
    A1 --> R
    A2 --> R
    W --> R
    W --> DB
    P --> A1
    P --> A2
    P --> AM
    G --> P
    CI --> REG
    REG -. "Approved Digest Deploy" .-> A1
    REG -. "Approved Digest Deploy" .-> A2
```

---

## Quick Start (Windows PowerShell & Linux/macOS)

### 1. Environment Setup
```bash
cp .env.example .env
# Generate a strong JWT secret and update .env placeholders:
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### 2. Run Hardened Stack with Docker Compose
```bash
docker compose up --build -d
python scripts/smoke_test.py --base-url http://127.0.0.1:8080
```
- API (via Nginx): `http://127.0.0.1:8080` (`GET /health`, `GET /ready`, `/docs` in dev)
- Prometheus: `http://127.0.0.1:9090` | Alertmanager: `http://127.0.0.1:9093` | Grafana: `http://127.0.0.1:3000`

### 3. Run Security Tests & Scans Locally
**PowerShell:**
```powershell
.\.venv\Scripts\pytest.exe -v tests/unit tests/security `
  --cov=app.security --cov=app.middleware --cov=app.core.config `
  --cov=app.api.v1.auth --cov=app.api.v1.users --cov=app.api.v1.audit
.\.venv\Scripts\bandit.exe -r app -c .bandit
.\.venv\Scripts\pip-audit.exe -r requirements.txt --no-deps --disable-pip
.\.venv\Scripts\ruff.exe check app tests/security
```

**Linux / macOS:**
```bash
pytest -v tests/unit tests/security
bandit -r app -c .bandit
pip-audit -r requirements.txt --no-deps --disable-pip
ruff check app tests/security
```

---

## Documentation Index

- **Security Assessment**: [ASSESSMENT_PLAN.md](docs/ASSESSMENT_PLAN.md) · [BASELINE.md](docs/BASELINE.md) · [THREAT_MODEL.md](docs/THREAT_MODEL.md) · [OWASP_REVIEW.md](docs/OWASP_REVIEW.md)
- **Findings & Remediation**: [SECURITY_FINDINGS.md](docs/SECURITY_FINDINGS.md) · [REMEDIATION_REPORT.md](docs/REMEDIATION_REPORT.md) · [SECURITY.md](SECURITY.md)
- **Scalability & Performance**: [CAPACITY_ESTIMATE.md](docs/CAPACITY_ESTIMATE.md) *(1-page)* · [CAPACITY_APPENDIX.md](docs/CAPACITY_APPENDIX.md) · [PERFORMANCE_REPORT.md](docs/PERFORMANCE_REPORT.md)
- **Operations**: [DEPLOYMENT.md](docs/DEPLOYMENT.md) · [MONITORING.md](docs/MONITORING.md) · [ROLLBACK_PLAN.md](docs/ROLLBACK_PLAN.md) · [BACKUP_RECOVERY.md](docs/BACKUP_RECOVERY.md)
- **Submission**: [DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) · [RETROSPECTIVE.md](docs/RETROSPECTIVE.md) · [SUBMISSION.md](docs/SUBMISSION.md) · [CHANGELOG.md](CHANGELOG.md)

## Repository Author & Links *(placeholders)*

- **Author**: `YOUR_NAME`
- **GitHub**: `https://github.com/siddhipatel15/Security-Hardening-Review-Legal`
- **Demo Video**: `PENDING`
