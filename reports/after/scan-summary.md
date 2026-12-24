# After-Remediation Scan Summary

- **Version**: LexShield `2.0.0` (branch `hardening/lexshield-v2`)
- **Compared Against**: Immutable baseline `87bc6a8485e58656fcbfe0571663a63274752373` (`baseline-v1.0.0`)
- **Scan Date (UTC)**: `2026-12-24`

## Tool Execution Summary

| Tool | Version | Status | Exit Code | Key Output | Evidence File |
|---|---|---|---|---|---|
| **Bandit** | `1.9.4` | Completed | `1` | 0 High, 0 Medium, 2 Low (reviewed FPs: `B311`, `B106`) | `reports/after/bandit.json` |
| **pip-audit** | `2.10.1` | Completed | `0` | **0 vulnerabilities** across 20 direct packages (`python-dotenv==1.2.2`, `PyJWT==2.15.1`) | `reports/after/pip-audit.json` |
| **Gitleaks** | `latest` (Docker) | Completed | `0` | **0 leaks** across `5 commits` (`1.09 MB` scanned) | `reports/after/gitleaks-redacted.json` |
| **CycloneDX SBOM** | `pip-audit` | Completed | `0` | Generated for hardened `requirements.txt` | `reports/security/sbom.cdx.json` |
| **Pytest + Cov** | `9.2.0` | Completed | `0` | **69 passed, 0 failed**, **91.67%** coverage on security-critical modules | `reports/tests/pytest-results.xml` |
| **Ruff** | `0.17.8` | Completed | `0` | **0 errors** | terminal output |
| **Mypy** | `2.5.0` | Completed | `1` | 67 files checked, 2 pre-existing minor typing issues | terminal output |
| **PostgreSQL Backup/Restore** | `postgres:16.6-alpine` | Completed | `0` | SHA-256 `OK`; `audit_logs=2, inventory=1, users=1` exact match | `docs/BACKUP_RECOVERY.md` |
| **Live Docker Stack & Smoke** | Compose v5.8.1 | Completed | `0` | All 10 containers healthy/Up; E2E auth/i18n/revoke/Prometheus `PASS` | `reports/deployment/live-verification.md` |
| **Locust (Scenario A)** | `2.32.10` (Docker) | Completed (throttled) | `1` | Real Nginx `503` burst throttling captured (100 users from 1 IP) | `reports/performance/normal/report.html` |
| **Trivy (fs & image)** | `latest` (Docker) | Blocked | `125` | Host `C:` drive reached `0.01 GB` free (`input/output error` unpacking 148 MB DB); configured in CI `.github/workflows/security.yml` | N/A |
| **OWASP ZAP** | `stable` (Docker) | Blocked | N/A | Host `C:` drive reached `0.01 GB` free during image extraction; scan guide in `security_scans/zap/README.md` | N/A |
