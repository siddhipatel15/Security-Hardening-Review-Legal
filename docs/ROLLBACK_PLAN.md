# LexShield — Rollback Plan

## 1. Objectives & Recovery Targets (Provisional)

| Objective | Proposed Target | Verification Status |
|---|---|---|
| **Recovery Time Objective (RTO)** | **30 minutes** | Proposed target (untested on live prod host) |
| **Recovery Point Objective (RPO)** | **15 minutes** | Proposed target (requires WAL archiving/cron backups) |

> Never roll back to a **known vulnerable public-facing release** (such as unmodified `baseline-v1.0.0` without authentication) unless an explicit senior risk acceptance decision and compensating network restrictions (VPN/IP allowlist) are in place.

## 2. Release Versioning

- Every release image is built via `.github/workflows/build.yml` with immutable Git commit SHA tag and registry digest (`@sha256:...`).
- Deployment history is appended to `reports/deployment/history.log` by `scripts/deploy.sh`.
- Database migrations follow **expand-and-contract** (`0002_security_hardening.py` keeps `orders.owner_user_id` and `reservations.owner_user_id` nullable so rollback of application containers does not crash on pre-existing rows).

## 3. Rollback Triggers

Initiate rollback assessment if any of the following occur post-deployment:
1. `/ready` fails continuously for > 2 minutes (`LexShieldDependencyDown` / `LexShieldInstanceDown`).
2. HTTP 5xx error rate exceeds 5% for > 2 minutes (`LexShieldHigh5xxRate`).
3. P95 latency stays > 500 ms for > 5 minutes with user impact.
4. Critical authentication regression (valid employees cannot sign in, or JWT verification fails).
5. Security regression (unexpected `200` on unauthenticated protected endpoint, authz bypass, or leaked secret).
6. Data integrity anomaly (violated `0 <= reserved_stock <= total_stock` invariant).

## 4. Decision Authority

- **On-call Backend Engineer**: Immediate containment (pause rollout / enable Nginx maintenance response if security bypass).
- **Senior Engineer / Tech Lead**: Approves container digest rollback or forward-fix decision.
- **Security Officer / Firm IT Lead**: Must approve any temporary compensating control if rollback touches security posture.

## 5. Step-by-Step Rollback Procedure

### A. Backward-Compatible Application Rollback (Preferred)
```bash
# Identify last known-good immutable image digest from reports/deployment/history.log
tail -n 10 reports/deployment/history.log

# Execute rollback script (switches api-1 & api-2 without destructive schema downgrade)
./scripts/rollback.sh ghcr.io/<OWNER>/lexshield-security-hardening@sha256:<PREVIOUS_DIGEST>
```

### B. Post-Rollback Verification
1. Verify `python3 scripts/smoke_test.py --base-url https://<HOST>` returns `PASS`.
2. Confirm Prometheus alerts (`LexShieldHigh5xxRate`, `LexShieldInstanceDown`) clear.
3. Inspect structured JSON logs filtered by `request_id` to confirm zero auth/DB errors.
4. Verify `audit_logs` continues capturing login and access events.

### C. Database Migration Considerations
- Do **not** blindly run `alembic downgrade -1` in production if it drops tables/columns containing new data (`users`, `audit_logs`).
- Prefer **forward fix** for minor bugs or **isolated backup restoration** (`scripts/restore_database.sh`) for catastrophic data corruption after taking a forensic snapshot.

## 6. Post-Incident Actions

1. Preserve sanitized logs, Prometheus metrics snapshots, and timeline.
2. Document root cause, blast radius, and corrective tests before re-attempting release.
3. Add a regression test ensuring the triggering defect cannot recur.
