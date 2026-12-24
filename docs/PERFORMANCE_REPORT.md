# LexShield — Performance Testing Report

## 1. Benchmark Status (Honest Disclosure)

- **Locust Load-Test Suite**: Implemented and committed at `load_tests/locustfile.py`.
- **Live 10× Execution Against Docker Stack**: **Not executed in this session** because the Docker Desktop Linux engine daemon was not running on the build host.
- **No fabricated benchmark numbers**: Zero synthetic RPS/latency charts are claimed as measured.

## 2. Planned Scenarios (`load_tests/locustfile.py`)

| Scenario | Users | Target Offered Rate | Objective |
|---|---|---|---|
| **A — Normal (1×)** | 100 | ~20 RPS | Baseline P95 latency, CPU, RAM, DB pool usage |
| **B — 10× Target** | 1,000 | ~200 RPS | Validate P95 < 500 ms, 5xx < 1%, zero overselling |
| **C — Burst / Abuse** | Spike | > rate limit | Verify HTTP `429 Retry-After` and recovery |
| **D — Security Overhead** | 100 | ~20 RPS | Compare baseline vs hardened (Argon2id, JWT, Redis, audit) |
| **E — Horizontal Scaling** | 200–1,000 | 40–200 RPS | Compare 1 replica vs 2 replicas vs 4 replicas |

## 3. Reproducible Commands (Once Docker Stack Is Running)

```bash
# Scenario A — Normal workload (2 minutes)
locust -f load_tests/locustfile.py --host http://127.0.0.1:8080 \
  --users 100 --spawn-rate 10 --run-time 2m --headless \
  --csv reports/performance/normal/results \
  --html reports/performance/normal/report.html

# Scenario B — 10x target ramp (5 minutes)
locust -f load_tests/locustfile.py --host http://127.0.0.1:8080 \
  --users 1000 --spawn-rate 25 --run-time 5m --headless \
  --csv reports/performance/ten-times/results \
  --html reports/performance/ten-times/report.html
```

Set `LEXSHIELD_LOAD_EMAIL` and `LEXSHIELD_LOAD_PASSWORD` to a dedicated synthetic load-test user (never commit credentials). Separate successful request latency from HTTP `429` rejected request latency when reporting final measurements.

## 4. Provisional Capacity Verdict

See [CAPACITY_ESTIMATE.md](CAPACITY_ESTIMATE.md) for the one-page sizing estimate. Until Locust runs are executed on target-class hardware, treat the 4-replica × 2-worker topology as an **engineering estimate** rather than verified throughput.
