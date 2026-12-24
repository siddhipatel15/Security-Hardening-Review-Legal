#!/usr/bin/env bash
# Authorized PostgreSQL restore verification script for LexShield.
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "Usage: $0 <path-to-backup.sql.gz>" >&2
  exit 1
fi

BACKUP_FILE="$1"
CHECKSUM_FILE="${BACKUP_FILE}.sha256"

: "${PGHOST:?Set PGHOST}"
: "${PGDATABASE:?Set PGDATABASE}"
: "${PGUSER:?Set PGUSER}"

if [[ ! -f "${BACKUP_FILE}" ]]; then
  echo "Backup file not found: ${BACKUP_FILE}" >&2
  exit 1
fi

if [[ -f "${CHECKSUM_FILE}" ]]; then
  echo "Verifying SHA-256 checksum..."
  sha256sum -c "${CHECKSUM_FILE}"
fi

echo "Restoring ${BACKUP_FILE} into database ${PGDATABASE} on ${PGHOST}..."
gunzip -c "${BACKUP_FILE}" | psql --set ON_ERROR_STOP=1
echo "Restore complete."
