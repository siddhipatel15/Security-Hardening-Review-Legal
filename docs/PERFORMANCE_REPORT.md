# LexShield — Performance Testing Report

## 1. Benchmark Execution Summary

- **Scenario A (Locust Normal Burst, `100` users, `20/s` spawn, `30s`)**: **Executed live** via `locustio/locust:2.32.10` against `http://host.docker.internal:8088` (Nginx → `api-1` + `api-2`). Artifacts:
  - [report.html](../reports/performance/normal/report.html)
  - [results_stats.csv](../reports/performance/normal/results_stats.csv)
  - [results_failures.csv](../reports/performance/normal/results_failures.csv)
  - [results_stats_history.csv](../reports/performance/normal/results_stats_history.csv)
- **Scenario B (10× Target, `1,000` users / `200 RPS`)**: **Not completed** — host `C:` drive dropped to `0.01 GB` free inside Docker Desktop's WSL2 VHDX during concurrent Trivy/ZAP image pulls.

## 2. Actual Measured Results — Scenario A (`reports/performance/normal/results_stats.csv`)

| Endpoint | Requests | Failures | RPS | Avg (ms) | Median (ms) | P95 (ms) | Max (ms) | Failure Detail |
|---|---|---|---|---|---|---|---|---|
| `POST /api/v1/auth/login` | 80 | 80 | 5.93 | 5,348 | 5,200 | 7,300 | 7,676 | `503 Service Temporarily Unavailable` (190 B Nginx default body) |
| `GET /health` | 28 | 28 | 2.07 | 2,147 | 2,400 | 4,100 | 4,262 | `503 Service Temporarily Unavailable` (190 B Nginx default body) |
| **Aggregated** | **108** | **108** | **8.00** | **4,518** | **4,600** | **6,900** | **7,676** | Single-IP burst rate limiting + concurrent WSL2 I/O contention |

## 3. Honest Analysis of Observed Behavior

1. **Nginx Rate/Connection Limiting Active**: The exact `190`-byte `503` response is Nginx's default `limit_req` / `limit_conn` rejection triggered when 100 simulated users spawned simultaneously from a **single Docker NAT IP** against `auth_limit 5r/s burst=10` and `conn_limit 20`.
2. **Test Environment Contention**: This run overlapped with heavy Trivy DB downloads and OWASP ZAP layer extraction inside the same WSL2 VM, inflating latencies artificially (non-representative of steady-state isolated API throughput).
3. **Key Engineering Takeaway**: For realistic load testing without tripping single-IP abuse protection, distribute synthetic clients across distinct source IPs or run a dedicated staging profile, stagger login ramps, and execute benchmarks **isolated** from image builds/scans.
4. **10× Capacity Status**: Do **not** claim 10× target throughput was verified here. The 4-replica × 2-worker design in [CAPACITY_ESTIMATE.md](CAPACITY_ESTIMATE.md) remains an **engineering estimate** pending isolated benchmarking on production-class hardware (or after moving Docker Desktop's VHDX to `D:`, which has `122.61 GB` free).

## 4. Reproducible Commands

```bash
# Move Docker Desktop disk image to a drive with ample free space first, then run isolated:
docker run --rm -v "${PWD}:/mnt/locust" \
  -e LEXSHIELD_LOAD_EMAIL=admin.demo@example.invalid \
  -e LEXSHIELD_LOAD_PASSWORD="<SYNTHETIC_PASSWORD>" \
  locustio/locust:2.32.10 -f /mnt/locust/load_tests/locustfile.py \
  --host http://host.docker.internal:8088 \
  --users 100 --spawn-rate 5 --run-time 2m --headless \
  --csv /mnt/locust/reports/performance/normal/results \
  --html /mnt/locust/reports/performance/normal/report.html
```
