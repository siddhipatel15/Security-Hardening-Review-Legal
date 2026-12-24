# After-Remediation Scan Summary

- **Version**: LexShield `2.0.0` (branch `hardening/lexshield-v2`)
- **Compared Against**: Immutable baseline `87bc6a8485e58656fcbfe0571663a63274752373` (`baseline-v1.0.0`)
- **Scan Date (UTC)**: `2026-12-24`

## Tool Execution Summary

| Tool | Version | Status | Exit Code | Key Output | Evidence File |
|---|---|---|---|---|---|
| **Bandit** | `1.9.4` | Completed | `1` | 0 High, 0 Medium, 2 Low (both reviewed false positives: `B311`, `B106`) | `reports/after/bandit.json` |
| **pip-audit** | `2.10.1` | Completed | `0` | **0 vulnerabilities** across 20 pinned packages (`python-dotenv==1.2.2`, `PyJWT==2.15.1`) | `reports/after/pip-audit.json` |
| **CycloneDX SBOM** | `pip-audit` | Completed | `0` | Generated for hardened `requirements.txt` | `reports/security/sbom.cdx.json` |
| **Pytest + Cov** | `9.2.0` | Completed | `0` | **69 passed, 0 failed**, **91.67%** coverage on security-critical modules | `reports/tests/pytest-results.xml` |
| **Ruff** | `0.17.8` | Completed | `0` | **0 errors** | terminal output |
| **Mypy** | `2.5.0` | Completed | `1` | 67 files checked, 2 pre-existing minor typing issues | terminal output |
| **Redacted Secret Scan** | PowerShell | Completed | `0` | **0** high-confidence secret hits | `reports/after/secret-scan-regex.json` |
| **Gitleaks / Trivy / ZAP** | N/A | Not run | N/A | CLI/Docker daemon unavailable locally; configured in CI & `security_scans/zap/` | N/A |
