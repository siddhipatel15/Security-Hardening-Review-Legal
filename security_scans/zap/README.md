# Authorized Local OWASP ZAP Baseline Scan

Never scan external hosts or production systems. Run only against an isolated local stack using synthetic accounts:

```bash
docker run --rm --network host -t ghcr.io/zaproxy/zaproxy:stable \
  zap-baseline.py -t http://127.0.0.1:8080 -r zap-report.html -I
```

OpenAPI-assisted passive API scan (authorized local target only):

```bash
docker run --rm --network host -v "$(pwd)/docs:/zap/wrk:ro" -t ghcr.io/zaproxy/zaproxy:stable \
  zap-api-scan.py -t /zap/wrk/openapi.json -f openapi -r zap-api-report.html -I
```

*Note*: Docker daemon was not running in the local build environment during this session, so ZAP execution is recorded honestly as `not_run_docker_daemon_unavailable`.
