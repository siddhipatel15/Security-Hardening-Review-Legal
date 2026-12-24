# Testing Guide — Inventory Reservation Engine (Legal)

All integration, concurrency, and end-to-end tests require **real PostgreSQL** (never SQLite) and never mock PostgreSQL row-level locking.

## 1. Start Isolated Test Infrastructure

```bash
docker compose -f docker-compose.test.yml up -d postgres-test redis-test celery-worker-test
```

Wait until services are healthy:

```bash
docker compose -f docker-compose.test.yml ps
```

## 2. Configure Test Environment Variables

On **Linux/macOS (bash)**:

```bash
export TEST_DATABASE_URL="postgresql+psycopg://inventory_test_user:test_password@localhost:5433/inventory_test_db"
export DATABASE_URL="$TEST_DATABASE_URL"
export REDIS_URL="redis://localhost:6380/0"
export CELERY_BROKER_URL="redis://localhost:6380/0"
```

On **Windows (PowerShell)**:

```powershell
$env:TEST_DATABASE_URL="postgresql+psycopg://inventory_test_user:test_password@localhost:5433/inventory_test_db"
$env:DATABASE_URL=$env:TEST_DATABASE_URL
$env:REDIS_URL="redis://localhost:6380/0"
$env:CELERY_BROKER_URL="redis://localhost:6380/0"
```

## 3. Install Development Dependencies

```bash
pip install -r requirements-dev.txt
```

## 4. Test Commands

### Run full suite (excluding e2e worker test)

```bash
pytest -v -m "not e2e"
```

### Run full suite including end-to-end Celery worker test

```bash
pytest -v
```

### Run only real PostgreSQL concurrency tests

```bash
pytest -v tests/integration/test_concurrency.py
```

### Run only end-to-end Celery worker expiry test

```bash
pytest -v tests/e2e/test_worker_expiry.py
```

### Run with coverage (target >= 85%)

```bash
pytest --cov=app --cov-report=term-missing -m "not e2e"
```

### Generate JUnit XML report

```bash
pytest --junitxml=reports/test-results.xml -m "not e2e"
```

### Generate self-contained HTML test report

```bash
pytest --html=reports/test-report.html --self-contained-html -m "not e2e"
```

### Lint and format checks

```bash
ruff check app tests scripts
ruff format --check app tests scripts
```

## 5. Run Live HTTP Concurrency Demo

With the main Docker Compose stack running (`docker compose up -d`):

```bash
python scripts/demo_concurrency.py --base-url http://localhost:8000 --stock 20 --requests 50 --workers 15
```

## 6. Clean Up Test Services

```bash
docker compose -f docker-compose.test.yml down -v
```
