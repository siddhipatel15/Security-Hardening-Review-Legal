# GitHub Submission Guide — Inventory Reservation Engine (Legal)

This document lists the mandatory deliverables and step-by-step instructions to submit the assignment cleanly.

## Deliverable 1: GitHub Repository Link

- **Recommended repository name:** `inventory-reservation-engine`
- **Recommended repository description:**

> A concurrency-safe inventory reservation engine for corporate law firms, built with FastAPI, PostgreSQL, SQLAlchemy, Redis and Celery, featuring automatic reservation expiry, multilingual localization and automated parallel order testing.

### Initialize and Push (run only after creating the empty GitHub repo)

```bash
git init
git add .
git commit -m "Initial implementation of inventory reservation engine"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/inventory-reservation-engine.git
git push -u origin main
```

Replace `YOUR_USERNAME` with your actual GitHub username. Never commit `.env` files, real credentials, or temporary caches.

## Deliverable 2: README

Verify that `README.md` is present at the repository root and renders Mermaid diagrams, tables, setup instructions, and actual test results accurately. Update the Author section placeholders before submission.

## Deliverable 3: Actual Passing Test Report Screenshot

1. Start the isolated test services:

   ```bash
   docker compose -f docker-compose.test.yml up -d postgres-test redis-test celery-worker-test
   ```

2. Run the automated test suite against PostgreSQL:

   ```bash
   pytest -v
   ```

3. Capture a genuine screenshot of the real terminal output showing all passing tests and save it as:

   ```text
   screenshots/passing-test-report.png
   ```

4. Optional recommended additional screenshots:
   - `screenshots/concurrency-test-output.png` (`pytest -v tests/integration/test_concurrency.py`)
   - `screenshots/swagger-ui.png` (`http://localhost:8000/docs`)
   - `screenshots/docker-services.png` (`docker compose ps`)
   - `screenshots/coverage-report.png` (`pytest --cov=app --cov-report=term-missing -m "not e2e"`)

5. Generate shareable report artifacts:

   ```bash
   pytest --junitxml=reports/test-results.xml -m "not e2e"
   pytest --html=reports/test-report.html --self-contained-html -m "not e2e"
   ```

Never fabricate screenshots or claim tests passed without executing them.
