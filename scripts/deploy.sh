#!/usr/bin/env bash
# Production deployment helper deploying an approved immutable image version.
set -euo pipefail

IMAGE_REF="${1:?Usage: $0 <registry/image@sha256:digest>}"
COMPOSE_FILES="-f docker-compose.yml -f docker-compose.prod.yml"

echo "Deploying approved image: ${IMAGE_REF}"
export LEXSHIELD_IMAGE="${IMAGE_REF}"

# Record previous image reference for rollback traceability.
mkdir -p reports/deployment
date -u +"%Y-%m-%dT%H:%M:%SZ deploying ${IMAGE_REF}" >> reports/deployment/history.log

docker compose ${COMPOSE_FILES} config > /dev/null
docker compose ${COMPOSE_FILES} run --rm migrate
docker compose ${COMPOSE_FILES} up -d api-1 api-2 celery-worker celery-beat nginx prometheus alertmanager grafana

echo "Running smoke verification..."
python3 scripts/smoke_test.py --base-url "${SMOKE_BASE_URL:-http://127.0.0.1:8080}"
echo "Deployment verified."
