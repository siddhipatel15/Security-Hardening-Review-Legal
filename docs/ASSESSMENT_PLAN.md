# LexShield — Security Assessment Plan

## 1. Document Metadata

| Field | Value |
|---|---|
| Project | LexShield — Legal Application Security Hardening |
| Repository | `lexshield-security-hardening` |
| Internship Task | Stage 4 — Security Hardening Review (Legal) |
| Client Scenario | Mid-size corporate law firm (synthetic environment only) |
| Review Target | `Inventory Reservation Engine — Legal` (reused T1 baseline) |
| Baseline Commit SHA | `87bc6a8485e58656fcbfe0571663a63274752373` |
| Baseline Git Tag | `baseline-v1.0.0` |
| Assessment Date | 2026-12-24 |
| Deadline | 29 January 2027 |
| Framework | OWASP Top 10:2025 & STRIDE Threat Modeling |

## 2. Authorization and Scope

### Authorized Targets
- Local workspace copy: `lexshield-security-hardening/` (T1 source directory remains unmodified).
- Isolated local Python virtual environment (`.venv`) and local test containers (PostgreSQL 16, Redis 7).
- Synthetic test accounts, synthetic orders, and synthetic inventory items only.

### Explicitly Out of Scope
- Any external websites, public APIs, or unrelated organizations.
- Production systems or real client/case data.
- Rewriting or deleting the original T1 repository directory.
- Publishing the unmodified vulnerable baseline to any public network.

## 3. Application Purpose and Context

The baseline application (`Inventory Reservation Engine — Legal`) is a FastAPI + PostgreSQL + SQLAlchemy 2.x + Alembic + Redis + Celery backend designed for a mid-size corporate law firm to manage office and legal inventory (document folders, stationery, encrypted corporate laptops, reference books, archive boxes) with concurrency-safe `SELECT ... FOR UPDATE` row-level locking, idempotency keys, automatic reservation expiry, and English/Hindi/Gujarati (`en`, `hi`, `gu`) localization.

Because the firm's internal operations, employee orders, and high-value equipment allocations are business-sensitive, this review evaluates confidentiality, integrity, availability, access control, configuration, supply chain, observability, and 10× scalability readiness.

## 4. Assessment Methodology

1. **Baseline Preservation**: Copy T1 into `lexshield-security-hardening`, commit unmodified state, and tag `baseline-v1.0.0`.
2. **Manual Architecture & Code Review**: Inspect all API routes, middleware, core config, database layer, repositories, services, workers, schemas, Dockerfiles, Compose files, `.env.example`, and GitHub Actions workflows.
3. **OWASP Top 10:2025 Mapping**: Systematically review A01:2025 through A10:2025 using documented evidence and honest status labels.
4. **STRIDE Threat Modeling**: Identify sensitive assets, actors, trust boundaries, threats, likelihood/impact, and mitigations.
5. **Automated Baseline Scanning**: Execute Bandit, `pip-audit`, Ruff, Mypy (plus Gitleaks/Trivy/OWASP ZAP where runtime binaries/Docker daemon are available; document any environment blocker explicitly).
6. **Prioritized Remediation**: Fix verified root causes without breaking existing concurrency safety or `en`/`hi`/`gu` i18n behavior.
7. **Automated Regression Testing**: Author dedicated pytest security regression tests per verified finding (`tests/security/regression/test_lex_XXX.py`).
8. **Post-Remediation Verification & Comparison**: Re-run comparable scans, record honest before/after deltas, and build production-ready Docker/Nginx/Prometheus/Grafana/CI/CD artifacts.
9. **10× Capacity Planning & Scalability Design**: Define provisional workload assumptions, calculate infrastructure budgets, and document bottlenecks/uncertainty clearly.

## 5. Severity Rating Methodology

- **Critical**: Immediate full compromise or unauthenticated manipulation/exposure of all business data or operations with low complexity.
- **High**: Significant unauthorized access, privilege escalation, credential/secret exposure, missing brute-force protection, or insecure network exposure.
- **Medium**: Defense-in-depth gaps, missing security logging/alerting, supply-chain pinning weaknesses, log/header injection, or bounded failure-handling gaps.
- **Low**: Minor hardening opportunities or limited-impact operational weaknesses.
- **Informational**: Observations, positive controls, or environment constraints with no direct vulnerability impact.

CVSS v4.0 vectors are provided where technically applicable; operational/design findings also note likelihood and impact justification.

## 6. Acceptance Criteria

- Immutable baseline preserved at `baseline-v1.0.0` (`87bc6a8485e58656fcbfe0571663a63274752373`).
- All 10 OWASP Top 10:2025 categories documented honestly.
- At least 5 genuine baseline security issues verified, remediated, and covered by automated regression tests.
- Actual before-and-after dependency scans (`pip-audit`) and static scans (`bandit`) stored in `reports/before/` and `reports/after/`.
- Existing concurrency invariants (`0 <= reserved_stock <= total_stock`) and `en`/`hi`/`gu` localization preserved.
- Zero fabricated findings, scan outputs, test results, benchmarks, or deployment URLs.
- Production hardening artifacts (Docker, Nginx, Prometheus, Grafana, Alertmanager, CI/CD, rollback plan, backup scripts, 1-page capacity estimate) completed and verified where local runtime permits.

## 7. Known Environmental Limitations (Baseline Stage)

- The host environment provides **Python 3.14.11** locally (`C:\Users\moksh\AppData\Local\Python\bin\python.exe`), while the project targets **Python 3.12** in Docker and CI. Dependency compatibility is explicitly checked and noted.
- **Docker Desktop CLI (`v5.8.1`)** is installed, but the Docker daemon Linux engine pipe (`npipe:////./pipe/dockerDesktopLinuxEngine`) was not running during initial baseline inspection. Any test or scanner requiring Docker (PostgreSQL/Redis containers, Trivy image scan, OWASP ZAP container scan, live Compose stack) must be marked as blocked unless Docker Desktop is started.
- **Gitleaks**, **Trivy**, and **OWASP ZAP** CLI binaries are not pre-installed on the host PATH.
