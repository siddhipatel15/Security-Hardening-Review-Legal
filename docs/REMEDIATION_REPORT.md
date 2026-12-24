# LexShield — Security Remediation Report

## 1. Before-and-After Comparison

> Scanner-specific alerts are kept separate from manually confirmed findings (`LEX-001` – `LEX-011`).

| Security Metric | Before (`baseline-v1.0.0`) | After (`v2.0.0`) | Change |
|---|---|---|---|
| Confirmed Critical findings | 1 (`LEX-001`) | 0 | -1 |
| Confirmed High findings | 4 (`LEX-002`–`LEX-005`) | 0 | -4 |
| Confirmed Medium findings | 5 (`LEX-006`–`LEX-010`) | 0 | -5 |
| Confirmed Low findings | 1 (`LEX-011`) | 0 | -1 |
| Vulnerable direct packages (`pip-audit`) | 1 (`python-dotenv==1.0.1`, 1 unique CVE `CVE-2026-28684`, 2 raw records) | **0** (20 direct packages scanned) | -1 package / -1 unique CVE |
| Mid-remediation dependency catch (`PyJWT`) | N/A (not in baseline) | Caught `2.10.1` (22 raw records) → upgraded to **`2.15.1`** (`0` vulns) | Resolved before final |
| Bandit High / Medium findings | 0 / 0 | 0 / 0 | 0 |
| Bandit Low findings (reviewed FP) | 1 (`B311` retry jitter) | 2 (`B311` retry jitter, `B106` `token_type="bearer"`) | +1 FP documented |
| High-confidence leaked secrets (regex) | 0 | 0 | 0 |
| Weak default `change_me` hits in prod Compose | Present in `docker-compose.yml` | Removed (required env interpolation) | Remediated |
| Automated unit + security regression tests | 0 security tests | **69 passed, 0 failed** (91.67% security module cov) | +69 executed |

## 2. Dependency Upgrades

| Package | Baseline Version | Initial Added Version | Final Version | Advisory Resolved |
|---|---|---|---|---|
| `python-dotenv` | `1.0.1` | `1.2.2` | **`1.2.2`** | `CVE-2026-28684` / `PYSEC-2026-2270` / `GHSA-mf9w-mj56-hr94` |
| `PyJWT` | *(not present)* | `2.10.1` *(flagged!)* | **`2.15.1`** | `CVE-2026-32597`, `CVE-2026-48522`–`48526`, `CVE-2026-102268`, `CVE-2026-102271` |

## 3. Verified Fixes & Regression Tests

All 11 confirmed findings (`LEX-001` – `LEX-011`) are remediated and covered by dedicated regression tests in `tests/security/regression/test_lex_001.py` through `test_lex_011.py`.

## 4. Remaining Limitations & Honest Blockers

1. **Docker Daemon Not Running**: Live multi-container Compose execution, PostgreSQL/Redis integration/concurrency re-runs (`tests/integration/`, `tests/e2e/`), Trivy container image scan, OWASP ZAP baseline scan, live backup restore rehearsal, and Locust 10× load tests require starting Docker Desktop.
2. **Transitive Dependencies**: `pip-audit` was run with `--no-deps --disable-pip` against `requirements.txt` because `pydantic-core==2.27.2` has no Python 3.14 Windows wheel; CI executes on Python 3.12 Linux matching the Dockerfile.
3. **2 Pre-existing Mypy Typing Notices**: `app/schemas/reservation.py:42` (`[prop-decorator]`) and `app/core/config.py:220` (`[call-arg]`).
4. **No Full Enterprise Compliance Claim**: Passing automated scans and unit tests does **not** certify the application as completely secure or regulatorily compliant (external penetration testing, SIEM shipping, SSO/MFA, and KMS secrets management remain recommended).
5. **Deviation from Suggested Stack**: Retained synchronous SQLAlchemy 2.x + `psycopg` instead of rewriting to `asyncpg` to preserve T1's battle-tested `SELECT ... FOR UPDATE` concurrency engine cleanly (per prompt instructions against unnecessary rewrites).
