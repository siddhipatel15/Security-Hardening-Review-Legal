# Before-Remediation Scan Summary

- **Target Commit**: `87bc6a8485e58656fcbfe0571663a63274752373` (`baseline-v1.0.0`)
- **Scan Date (UTC)**: `2026-12-24`
- **Source Application**: Unmodified copy of `T1 Inventory Reservation Engine — Legal`

## Tool Execution Summary

| Tool | Version | Status | Exit Code | Key Output | Evidence File |
|---|---|---|---|---|---|
| **Bandit** | `1.9.4` | Completed | `1` | 1 Low-severity (`B311` retry jitter — reviewed non-security) | `reports/before/bandit.json` |
| **pip-audit** | `2.10.1` | Completed | `1` | 1 vulnerable package (`python-dotenv==1.0.1`), 1 unique advisory (`CVE-2026-28684` / `PYSEC-2026-2270`), 2 raw duplicate records | `reports/before/pip-audit.json` |
| **Ruff** | `0.17.8` | Completed | `1` | 2 `UP046` modernization warnings in `app/schemas/common.py` | terminal output |
| **Redacted Secret Regex Scan** | PowerShell | Completed | `0` | 0 leaked real credentials; 17 weak/placeholder hits (`change_me`, `test_password`) | `reports/before/secret-scan-regex.json` |
| **Gitleaks** | N/A | Not run | N/A | CLI not installed locally (configured in `.github/workflows/security.yml`) | N/A |
| **Trivy** | N/A | Not run | N/A | CLI not installed & Docker daemon stopped (configured in `.github/workflows/security.yml`) | N/A |
| **OWASP ZAP** | N/A | Not run | N/A | Docker daemon stopped; authorized local scan config provided in `security_scans/zap/` | N/A |

## Key Notes

1. `pip-audit` was executed with `--no-deps --disable-pip` against the exact unmodified `requirements.txt` manifest (17 direct pinned packages). Transitive dependencies were **not** resolved during this baseline manifest scan; they are audited separately in the post-remediation step.
2. `pip-audit` returned **exit code 1** specifically because it detected a real vulnerability (`CVE-2026-28684`), not because the scanner failed.
3. No real private keys, API keys, or cloud credentials were found. Placeholder defaults (`change_me`) in `docker-compose.yml` and `.env.example` are genuine configuration findings (`LEX-005`).
4. Baseline `reports/before/dependency-manifest.txt` and `reports/security/sbom-baseline.cdx.json` preserve the exact baseline package versions.
