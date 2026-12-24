# LexShield — Backup and Recovery Guide

## 1. Scope

Covers authorized PostgreSQL backup, integrity verification, retention, and isolated restoration for LexShield using `scripts/backup_database.sh` and `scripts/restore_database.sh`.

## 2. Backup Policy

- **Frequency**: Daily full logical backup (`pg_dump`) + recommended 15-minute WAL archiving in production to meet the provisional 15-minute RPO.
- **Permissions**: Backup directory created with `chmod 700`; archives and `.sha256` checksum files created with `chmod 600`.
- **Credentials**: Never embedded in scripts; injected via environment variables (`PGHOST`, `PGDATABASE`, `PGUSER`, `PGPASSWORD` or `.pgpass`).
- **Retention**: 30 days daily off-host encrypted object storage (AES-256 / SSE-KMS); exclude backups from Git via `.gitignore` (`backups/`, `*.sql.gz`).
- **Encryption at Rest**: Note that `pg_dump | gzip` produces plaintext-compressed SQL — production MUST store backups on encrypted volumes/object storage (e.g., S3 SSE-KMS or LUKS) or pipe through GPG/age encryption.

## 3. Running a Backup

```bash
export PGHOST=127.0.0.1
export PGDATABASE=lexshield
export PGUSER=lexshield_admin
export PGPASSWORD="<FROM_SECRETS_MANAGER>"
./scripts/backup_database.sh
```

## 4. Verifying & Restoring in an Isolated Environment

```bash
export PGHOST=127.0.0.1
export PGDATABASE=lexshield_restore_verify
export PGUSER=lexshield_admin
export PGPASSWORD="<FROM_SECRETS_MANAGER>"
./scripts/restore_database.sh backups/lexshield_20261224T060000Z.sql.gz
```

## 5. Live Rehearsal Verification Evidence (`2026-12-24T08:00:31Z`)

Executed directly against the running `lexshield_postgres` (`postgres:16.6-alpine`) container using synthetic records:

```text
Archive      : /tmp/lexshield_rehearsal_20261224T080031Z.sql.gz
SHA-256      : a6e7dad8dbc3b42cc6cc64fd3ab7f5b3c6b6ef9c1d0edb3a5669b7f57cf118aa (OK)
Target DB    : lexshield_restore_verify (disposable isolated database)
Source counts: audit_logs=2, inventory=1, users=1
Restored     : audit_logs=2, inventory=1, users=1
Match        : True
Cleanup      : Dropped lexshield_restore_verify and removed temp archive
```

> Note: This verifies logical backup/checksum/restore integrity on synthetic data; production RTO (30 min) and RPO (15 min) targets remain provisional until tested with realistic production data volume and off-host WAL archiving.
