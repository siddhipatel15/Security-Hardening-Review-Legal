#!/usr/bin/env bash
# Authorized PostgreSQL backup script for LexShield (no embedded credentials).
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP_FILE="${BACKUP_DIR}/lexshield_${TIMESTAMP}.sql.gz"

: "${PGHOST:?Set PGHOST}"
: "${PGDATABASE:?Set PGDATABASE}"
: "${PGUSER:?Set PGUSER}"

mkdir -p "${BACKUP_DIR}"
chmod 700 "${BACKUP_DIR}"

echo "[$(date -u +%FT%TZ)] Creating backup: ${BACKUP_FILE}"
pg_dump --format=plain --no-owner --no-privileges | gzip -9 > "${BACKUP_FILE}"
chmod 600 "${BACKUP_FILE}"
sha256sum "${BACKUP_FILE}" > "${BACKUP_FILE}.sha256"
chmod 600 "${BACKUP_FILE}.sha256"

echo "[$(date -u +%FT%TZ)] Backup complete and checksummed."
