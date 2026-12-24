# LexShield — Retrospective

> *Note: Personal reflection statements below are drafted strictly from verified project evidence and marked for the intern's personal review and confirmation before submission.*

## 1. Project Overview

LexShield hardened the reused Stage 1 `Inventory Reservation Engine — Legal` backend against OWASP Top 10:2025, adding Argon2id + PyJWT authentication, deny-by-default RBAC, owner-scoped idempotency, Redis atomic rate limiting, security headers/CORS, secret validation, persistent audit logging, log redaction, Prometheus/Grafana/Alertmanager observability, Nginx TLS proxy config, multi-stage Docker hardening, SHA-pinned GitHub Actions CI/CD, backup/restore/rollback scripts, and a one-page 10× capacity estimate.

## 2. What Went Well

- Reusing a genuine Stage 1 application rather than inventing synthetic flaws yielded **11 authentic, high-value findings** including real CVEs.
- Running `pip-audit` iteratively **after** adding new security packages caught `PyJWT==2.10.1` advisories immediately, leading to an upgrade to `2.15.1` and a clean `0 vulnerabilities` final report.
- Existing T1 concurrency locking (`SELECT ... FOR UPDATE`, canonical lock ordering) and `en`/`hi`/`gu` localization remained intact while adding security layers.
- Achieved **69/69 passing unit + security regression tests** and **91.67% coverage** across security-critical modules, with Ruff clean (`0 errors`).

## 3. Challenges Encountered

- **Host Python 3.14 vs. Target Python 3.12**: `pydantic==2.10.6` (`pydantic-core==2.27.2`) lacked Python 3.14 Windows binary wheels; solved locally with binary-wheel installs for testing while keeping `requirements.txt` and Docker/CI pinned to Python 3.12.
- **Docker Daemon & Local Security CLIs Unavailable**: Docker Desktop engine pipe was stopped and `gitleaks`/`trivy`/`zap` CLIs were not installed locally. Handled honestly by documenting blockers clearly and shipping CI workflows + scan guides rather than fabricating results.
- **Test Fixture Isolation**: Initial regression run caught a `DetachedInstanceError` in `tests/security/conftest.py` (`expire_on_commit=False`) — fixed cleanly on the next pass.

## 4. What I Would Improve Next *(for intern confirmation)*

- Start Docker Desktop early so PostgreSQL/Redis integration tests, Trivy image scans, OWASP ZAP baseline scans, backup restoration drills, and Locust 10× benchmarks all execute live in the same session.
- Integrate a full hash-pinned lockfile (`pip-compile --generate-hashes`) for Python 3.12 so transitive dependencies are audited automatically.
- Add PgBouncer, external KMS/Vault secrets rotation, enterprise SSO/MFA, and WORM/SIEM shipping for `audit_logs`.

## 5. Key Learning Outcomes *(for intern confirmation)*

- Practical OWASP Top 10:2025 auditing and STRIDE threat modeling on a real backend.
- Implementing defense-in-depth auth (Argon2id off-event-loop, timing equalization, JWT claim validation, JTI revocation, RBAC, BOLA ownership checks).
- Interpreting scanner results critically (separating genuine CVEs from reviewed false positives like Bandit `B311` and `B106`).
- Designing for 10× load without weakening security controls.
