"""Pytest configuration and shared fixtures using an isolated PostgreSQL database."""

from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_TEST_DB_URL = (
    "postgresql+psycopg://inventory_user:test_password@localhost:5433/inventory_test_db"
)

# Ensure Settings always sees a valid DATABASE_URL during unit test imports.
os.environ.setdefault("DATABASE_URL", os.getenv("TEST_DATABASE_URL", DEFAULT_TEST_DB_URL))
os.environ.setdefault("REDIS_URL", os.getenv("TEST_REDIS_URL", "redis://localhost:6379/1"))
os.environ.setdefault(
    "CELERY_BROKER_URL",
    os.getenv("TEST_CELERY_BROKER_URL", os.getenv("TEST_REDIS_URL", "redis://localhost:6379/1")),
)


def _get_test_database_url() -> str:
    url = os.getenv("TEST_DATABASE_URL") or os.getenv("DATABASE_URL")
    if not url:
        pytest.fail("TEST_DATABASE_URL must be configured for PostgreSQL integration tests.")
    if url.startswith("sqlite"):
        pytest.fail("SQLite is prohibited for tests. Configure a PostgreSQL TEST_DATABASE_URL.")
    return url


@pytest.fixture(scope="session")
def test_database_url() -> str:
    return _get_test_database_url()


@pytest.fixture(scope="session")
def migrated_engine(test_database_url: str):
    """Apply Alembic migrations once per session against the test PostgreSQL database."""
    from app.core.database import get_engine, reset_engine

    os.environ["DATABASE_URL"] = test_database_url
    alembic_cfg = Config(str(PROJECT_ROOT / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(PROJECT_ROOT / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", test_database_url)
    command.upgrade(alembic_cfg, "head")

    reset_engine(test_database_url)
    engine = get_engine()
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def session_factory(migrated_engine) -> sessionmaker[Session]:
    """Return a sessionmaker bound to the migrated PostgreSQL test database."""
    return sessionmaker(
        bind=migrated_engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
        class_=Session,
    )


@pytest.fixture(autouse=True)
def clean_database(request: pytest.FixtureRequest) -> Generator[None, None, None]:
    """Truncate all tables before each integration/concurrency/e2e test."""
    path_str = str(request.node.fspath)
    needs_db = "integration" in path_str or "e2e" in path_str
    if not needs_db:
        yield
        return

    engine = request.getfixturevalue("migrated_engine")
    with engine.begin() as conn:
        conn.execute(
            text("TRUNCATE TABLE reservations, orders, inventory RESTART IDENTITY CASCADE")
        )
    yield


@pytest.fixture
def db_session(session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    """Yield an isolated SQLAlchemy session for direct service/repository tests."""
    session = session_factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def client(migrated_engine) -> Generator[TestClient, None, None]:
    """Yield a FastAPI TestClient wired to the migrated PostgreSQL test database."""
    from app.main import create_app

    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
