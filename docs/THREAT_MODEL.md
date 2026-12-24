# LexShield — Threat Model (STRIDE)

## 1. Scope and Methodology

This threat model applies **STRIDE** (Spoofing, Tampering, Repudiation, Information Disclosure, Denial of Service, Elevation of Privilege) to the `Inventory Reservation Engine — Legal` baseline and guides the hardened `LexShield` architecture.

## 2. Sensitive Assets

| Asset ID | Asset | Sensitivity | Confidentiality / Integrity / Availability |
|---|---|---|---|
| AS-01 | User accounts & Argon2id password hashes | High | C / I / A |
| AS-02 | JWT signing secret & refresh tokens | Critical | C / I |
| AS-03 | Employee orders (`employee_reference`, status) | High | C / I |
| AS-04 | Legal office inventory & equipment stock levels | High | I / A |
| AS-05 | Reservation records & idempotency keys | High | C / I |
| AS-06 | Security audit logs (`audit_logs`) | High | I / C / A |
| AS-07 | Database & Redis credentials / `.env` secrets | Critical | C / I |
| AS-08 | API availability & concurrency invariants | High | A / I |
| AS-09 | CI/CD pipeline & container image provenance | High | I |

## 3. Threat Actors

- **Anonymous external attacker** — unauthenticated internet or corporate-LAN caller probing endpoints.
- **Authenticated employee / legal assistant** — legitimate low-privilege user attempting horizontal/vertical access.
- **Malicious insider** — staff tampering with stock counts, orders, or audit records.
- **Compromised service/dependency** — vulnerable Python package, compromised container image, or untrusted CI action.
- **Automated abuse / bot** — brute-force credential stuffing or high-rate flooding against API/login endpoints.

## 4. Data Flow and Trust Boundaries

```mermaid
flowchart TD
    subgraph TB0["Untrusted Zone"]
        U[Authorized Users / Attackers]
        EXT[External Internet]
    end
    subgraph TB1["Edge / DMZ"]
        N[Nginx Reverse Proxy & TLS 1.3]
    end
    subgraph TB2["Application Network (Internal)"]
        A1[FastAPI Replica 1]
        A2[FastAPI Replica 2]
        W[Celery Worker & Beat]
    end
    subgraph TB3["Data & Secrets Network (Internal Only)"]
        DB[(PostgreSQL 16 - Least Privilege)]
        R[(Redis 7 - Auth + AOF)]
    end
    subgraph TB4["Observability Network (Localhost / Internal)"]
        P[Prometheus]
        AM[Alertmanager]
        G[Grafana]
    end

    U -- "HTTPS + JWT + X-Request-ID" --> N
    EXT -. "Blocked / Rate Limited" .-> N
    N -- "HTTP + Trusted Proxy Headers" --> A1
    N -- "HTTP + Trusted Proxy Headers" --> A2
    A1 -- "TLS/SQL (Runtime Role)" --> DB
    A2 -- "TLS/SQL (Runtime Role)" --> DB
    A1 -- "AUTH + Rate Limit / Broker" --> R
    A2 -- "AUTH + Rate Limit / Broker" --> R
    W -- "AUTH Broker" --> R
    W -- "SQL (Runtime Role)" --> DB
    P -- "Internal /metrics scrape" --> A1
    P -- "Internal /metrics scrape" --> A2
    P --> AM
    G --> P
```

## 5. STRIDE Threat Register

| Threat ID | Asset | STRIDE | Threat Scenario | Likelihood | Impact | Severity | Existing Control (Baseline) | Planned / Implemented Mitigation | Verification | Residual Risk |
|---|---|---|---|---|---|---|---|---|---|---|
| TM-01 | AS-03, AS-04, AS-05 | Spoofing | Anonymous caller accesses or mutates orders, stock, and reservations without identity verification | High | Critical | Critical | None | PyJWT HS256/strict claim verification + active DB user check + Argon2id (`LEX-001`) | `test_lex_001.py`, `test_authentication.py` | Low (token theft mitigated via short 15m TTL + revocation) |
| TM-02 | AS-01, AS-02 | Spoofing | Credential stuffing or brute-force password guessing against `/api/v1/auth/login` | High | High | High | None | Redis-backed atomic per-IP & per-account rate limiting, HTTP 429, fail-closed (`LEX-006`) | `test_lex_006.py`, `test_rate_limiting.py` | Low (distributed botnets still require WAF/MFA) |
| TM-03 | AS-03, AS-05 | Information Disclosure / Elevation of Privilege | Authenticated employee supplies another user's `employee_reference`, guesses `order_id`, or replays another user's `Idempotency-Key` | High | High | High | UUID IDs only | Server-side owner binding (`owner_user_id`), scoped idempotency keys, deny-by-default RBAC (`LEX-002`) | `test_lex_002.py`, `test_authorization.py` | Low |
| TM-04 | AS-04 | Tampering | Unauthorized employee manipulates `total_stock` or updates SKU metadata | High | High | High | `CHECK` constraints (`0 <= reserved <= total`) | Role guard (`ADMIN` / `INVENTORY_MANAGER` only) on write/adjust endpoints + audit log (`LEX-001`, `LEX-009`) | `test_lex_001.py`, `test_authorization.py` | Low |
| TM-05 | AS-07 | Information Disclosure / Tampering | Direct LAN/network access to exposed PostgreSQL (`5432`) or unauthenticated Redis (`6379`) | Medium | Critical | High | Docker bridge only (still bound to `0.0.0.0`) | Internal-only Docker network, no published DB/Redis ports in prod, Redis `--requirepass` + ACL (`LEX-004`) | Compose config test, `test_lex_004.py` | Low |
| TM-06 | AS-02, AS-07 | Information Disclosure | Weak default secrets (`change_me`) or leaked JWT keys allow forged tokens or DB takeover | Medium | Critical | High | None | Fail-fast Pydantic production secret validation, `.env` excluded from Git, no insecure defaults (`LEX-005`) | `test_lex_005.py`, `test_secret_handling.py` | Low (requires external secrets manager in prod) |
| TM-07 | AS-06 | Repudiation | Malicious stock adjustments, privilege changes, or failed logins leave no immutable trail | High | Medium | Medium | Ephemeral stdout JSON logs only | Persistent `audit_logs` DB table + structured security event logging + redaction (`LEX-009`) | `test_lex_009.py`, `test_sensitive_logging.py` | Medium (DB admin could still tamper without WORM/SIEM shipping) |
| TM-08 | AS-06 | Tampering | Attacker injects CRLF/control chars or oversized payload in `X-Request-ID` header | Medium | Low | Medium | None | Strict regex + length (max 64) validation, fallback to server UUID4 (`LEX-008`) | `test_lex_008.py` | Low |
| TM-09 | AS-08 | Denial of Service | Unbounded API requests, wildcard `ILIKE` queries, or slow DB queries exhaust workers/pool | Medium | High | High | Pagination max 100 | Nginx rate/body limits, Redis API throttling, escaped `ILIKE`, DB `statement_timeout` (`LEX-006`, `LEX-008`, `LEX-010`) | `test_lex_008.py`, `test_lex_010.py`, Locust | Medium (L3/L4 DDoS needs upstream cloud WAF) |
| TM-10 | AS-09 | Tampering | Vulnerable dependency, unpinned base image digest, or mutable CI action introduces supply-chain compromise | Medium | High | Medium | Version pins in `requirements.txt` | Digest-pinned base image, SHA-pinned CI actions, `security.yml` (Bandit/pip-audit/Gitleaks/Trivy/SBOM) (`LEX-007`) | `reports/after/`, CI workflow checks | Low (continuous Dependabot monitoring required) |
| TM-11 | AS-01..AS-07 | Information Disclosure | Missing security headers, permissive CORS, debug mode, or public Swagger/metrics leak internals | Medium | Medium | Medium | Generic error handlers | Strict security headers, explicit CORS allowlist, prod OpenAPI disable, internal `/metrics` (`LEX-003`) | `test_lex_003.py`, `test_security_headers.py` | Low |
| TM-12 | AS-08 | Denial of Service / Tampering | Dependency outage (Redis/DB down) causes fail-open auth bypass or hanging requests | Medium | High | High | Basic `/ready` check | Fail-closed auth/rate-limit on Redis outage, bounded timeouts, transaction rollback (`LEX-010`) | `test_failure_handling.py`, `test_lex_010.py` | Low |

## 6. Residual Risks and Out-of-Scope Mitigations

- **External SIEM / WORM Audit Storage**: In production, ship `audit_logs` and container JSON logs to an append-only SIEM (beyond local Docker scope).
- **TLS Certificate Lifecycle**: Local demonstrations run HTTP on `localhost`; production Nginx config documents TLS 1.3 and Certbot/ACME renewal.
- **MFA & Enterprise SSO**: Password + Argon2id + short-lived JWT is implemented; SAML/OIDC SSO + hardware MFA are recommended future enterprise controls.
- **Malware Scanning**: The baseline application does not handle arbitrary file uploads (inventory metadata only); if legal document uploads are added later, integrate ClamAV/object-storage scanning.
