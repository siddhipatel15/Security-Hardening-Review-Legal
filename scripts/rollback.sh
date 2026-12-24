#!/usr/bin/env bash
# Rollback helper switching runtime API containers to a previously approved image digest.
set -euo pipefail

PREVIOUS_IMAGE="${1:?Usage: $0 <previous-approved-registry/image@sha256:digest>}"
COMPOSE_FILES="-f docker-compose.yml -f docker-compose.prod.yml"

echo "Rolling back to approved image: ${PREVIOUS_IMAGE}"
export LEXSHIELD_IMAGE="${PREVIOUS_IMAGE}"

mkdir -p reports/deployment
date -u +"%Y-%m-%dT%H:%M:%SZ rollback ${PREVIOUS_IMAGE}" >> reports/deployment/history.log

# Does NOT automatically downgrade DB schema (prefer backward-compatible expand/contract).
docker compose ${COMPOSE_FILES} up -d --no-deps api-1 api-2
python3 scripts/smoke_test.py --base-url "${SMOKE_BASE_URL:-http://127.0.0.1:8080}"
echo "Rollback verified. Review database compatibility and incident logs."
