# LexShield — Five-Minute Demonstration Script

> **Note**: This is a prepared speaking script and screen-action checklist. The actual video must be recorded and uploaded by the intern; no video is claimed to exist yet.

## 0:00–0:30 — Introduction
- **Screen**: GitHub repo overview / `README.md` title section.
- **Narration**: "Hi, I'm presenting LexShield — Legal Application Security Hardening, my Stage 4 capstone project. Rather than building a fake vulnerable app, I reused and hardened my Stage 1 project — the Inventory Reservation Engine for a mid-size corporate law firm — preserving its concurrency safety and English/Hindi/Gujarati localization while addressing genuine OWASP Top 10:2025 findings."

## 0:30–1:00 — Architecture & Threat Model
- **Screen**: `docs/diagrams/threat_model.mmd` and `docs/THREAT_MODEL.md`.
- **Narration**: "I preserved the unmodified baseline at tag `baseline-v1.0.0` and modeled assets, actors, and trust boundaries using STRIDE. The hardened topology isolates PostgreSQL and authenticated Redis inside internal Docker networks behind an Nginx reverse proxy and two stateless FastAPI replicas."

## 1:00–2:00 — Security Findings & Verified Fixes
- **Screen**: `docs/SECURITY_FINDINGS.md` traceability table, then `tests/security/regression/test_lex_001.py` & `test_lex_002.py`.
- **Narration**: "I documented 11 confirmed findings across OWASP Top 10:2025 — including Critical missing auth/RBAC (`LEX-001`), High BOLA/IDOR and global idempotency key replay (`LEX-002`), missing security headers/CORS/prod docs gating (`LEX-003`), exposed DB/Redis ports (`LEX-004`), weak default secrets (`LEX-005`), missing Redis rate limiting (`LEX-006`), and a real `python-dotenv` vulnerability `CVE-2026-28684` (`LEX-007`). I also caught and upgraded `PyJWT` from `2.10.1` to `2.15.1` after our own post-change `pip-audit` run flagged 2026 advisories."

## 2:00–2:45 — Automated Verification & Scans
- **Screen**: `reports/tests/test-report.html`, `reports/before/pip-audit.json` vs `reports/after/pip-audit.json`, `reports/after/bandit.json`.
- **Narration**: "Every finding has a dedicated regression test. Here are the real Pytest results, coverage breakdown, and before-and-after `pip-audit` comparison showing zero known vulnerabilities in `requirements.txt` after remediation. I also transparently document Bandit's two reviewed low-severity false positives (`B311` retry jitter and `B106` `token_type='bearer'`)."

## 2:45–3:30 — CI/CD, Container Hardening & Deployment Config
- **Screen**: `.github/workflows/ci.yml`, `security.yml`, `Dockerfile`, `docker-compose.yml`, `docker-compose.prod.yml`.
- **Narration**: "I added a multi-stage non-root Dockerfile with pinned pip, SHA-pinned GitHub Actions with least-privilege permissions, Dependabot, CycloneDX SBOM export, and separated dev/prod Compose overrides."

## 3:30–4:15 — Monitoring & 10× Capacity Estimate
- **Screen**: `monitoring/prometheus/alert_rules.yml`, `monitoring/grafana/dashboards/security.json`, `docs/CAPACITY_ESTIMATE.md`.
- **Narration**: "LexShield exposes low-cardinality Prometheus metrics, provisioned Grafana dashboards, Alertmanager rules, and persistent PostgreSQL `audit_logs`. For the 10× constraint (provisional 200 RPS / 1,000 concurrent users), this one-page estimate budgets 4 replicas × 2 workers, PostgreSQL connection headroom, Argon2id memory, Redis sizing, and scaling bottlenecks."

## 4:15–4:45 — Rollback & Recovery
- **Screen**: `docs/ROLLBACK_PLAN.md`, `scripts/rollback.sh`, `scripts/backup_database.sh`.
- **Narration**: "Releases use immutable SHA digests and expand-and-contract migrations (`0002_security_hardening`), enabling fast container rollback without destructive schema downgrades, backed by checksummed PostgreSQL backup/restore scripts."

## 4:45–5:00 — Conclusion
- **Screen**: `docs/RETROSPECTIVE.md` & `README.md`.
- **Narration**: "Overall, LexShield delivers verified security fixes, real scan evidence, production readiness configs, and honest documentation of remaining blockers like starting Docker Desktop for live ZAP/Trivy/Locust runs. Thank you for watching!"
