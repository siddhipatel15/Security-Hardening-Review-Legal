"""Isolated fixtures for LexShield security regression tests (no live PG/Redis required)."""

from __future__ import annotations

import time
import uuid
from collections.abc import Generator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import get_security_store
from app.main import create_app
from app.models import Base
from app.models.inventory import Inventory
from app.models.user import User
from app.security.jwt_handler import create_access_token
from app.security.password_hashing import hash_password
from app.security.permissions import UserRole
from app.security.rate_limiter import RedisSecurityStore


class InMemoryRedisDouble:
    """Thread-safe minimal Redis double supporting atomic Lua rate-limit & revocation tests."""

    def __init__(self) -> None:
        self._data: dict[str, tuple[str, float]] = {}
        self.fail_next: bool = False

    def _check_fail(self) -> None:
        if self.fail_next:
            raise RedisConnectionError("Simulated Redis outage")

    def _prune(self, key: str) -> None:
        item = self._data.get(key)
        if item is not None and item[1] <= time.monotonic():
            del self._data[key]

    def get(self, key: str) -> str | None:
        self._check_fail()
        self._prune(key)
        item = self._data.get(key)
        return item[0] if item else None

    def ttl(self, key: str) -> int:
        self._check_fail()
        self._prune(key)
        item = self._data.get(key)
        if item is None:
            return -2
        return max(1, int(item[1] - time.monotonic()))

    def expire(self, key: str, seconds: int) -> bool:
        self._check_fail()
        self._prune(key)
        item = self._data.get(key)
        if item is None:
            return False
        self._data[key] = (item[0], time.monotonic() + seconds)
        return True

    def delete(self, key: str) -> int:
        self._check_fail()
        return 1 if self._data.pop(key, None) is not None else 0

    def setex(self, key: str, seconds: int, value: str) -> bool:
        self._check_fail()
        self._data[key] = (value, time.monotonic() + seconds)
        return True

    def exists(self, key: str) -> int:
        self._check_fail()
        self._prune(key)
        return 1 if key in self._data else 0

    def eval(self, script: str, numkeys: int, key: str, window_seconds: int) -> list[int]:
        self._check_fail()
        self._prune(key)
        item = self._data.get(key)
        if item is None:
            count = 1
            exp = time.monotonic() + int(window_seconds)
        else:
            count = int(item[0]) + 1
            exp = item[1]
        self._data[key] = (str(count), exp)
        return [count, max(1, int(exp - time.monotonic()))]


@pytest.fixture
def security_env(monkeypatch: pytest.MonkeyPatch) -> Generator[dict[str, Any], None, None]:
    """Configure an isolated SQLite + FastAPI TestClient environment with real Argon2id & JWT."""
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    monkeypatch.setenv("APP_ENV", "testing")
    monkeypatch.setenv("APP_DEBUG", "false")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-signing-key-with-sufficient-entropy-48bytes!")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_FAILURE_MODE", "closed")
    monkeypatch.setenv("LOGIN_MAX_ATTEMPTS_PER_ACCOUNT", "3")
    monkeypatch.setenv("LOGIN_MAX_ATTEMPTS_PER_IP", "10")
    monkeypatch.setenv("ENABLE_DOCS", "true")
    monkeypatch.setenv("ALLOWED_ORIGINS", "http://localhost:8080")
    monkeypatch.setenv("HSTS_ENABLED", "false")
    get_settings.cache_clear()
    get_security_store.cache_clear()

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
        class_=Session,
    )

    redis_double = InMemoryRedisDouble()
    security_store = RedisSecurityStore(client=redis_double)  # type: ignore[arg-type]

    app = create_app()

    def _override_db() -> Generator[Session, None, None]:
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_security_store] = lambda: security_store

    # Seed synthetic users & inventory
    db = session_factory()
    pw = "LegalFirm#TestPass2026!"
    admin = User(
        id=uuid.uuid4(),
        full_name="Synthetic Admin",
        email="admin@example.invalid",
        employee_reference="EMP-ADMIN-001",
        password_hash=hash_password(pw),
        role=UserRole.ADMIN.value,
        is_active=True,
    )
    manager = User(
        id=uuid.uuid4(),
        full_name="Synthetic Manager",
        email="manager@example.invalid",
        employee_reference="EMP-MGR-001",
        password_hash=hash_password(pw),
        role=UserRole.INVENTORY_MANAGER.value,
        is_active=True,
    )
    lawyer_a = User(
        id=uuid.uuid4(),
        full_name="Synthetic Lawyer A",
        email="lawyer.a@example.invalid",
        employee_reference="EMP-LAW-001",
        password_hash=hash_password(pw),
        role=UserRole.LAWYER.value,
        is_active=True,
    )
    lawyer_b = User(
        id=uuid.uuid4(),
        full_name="Synthetic Lawyer B",
        email="lawyer.b@example.invalid",
        employee_reference="EMP-LAW-002",
        password_hash=hash_password(pw),
        role=UserRole.LAWYER.value,
        is_active=True,
    )
    inactive = User(
        id=uuid.uuid4(),
        full_name="Inactive User",
        email="inactive@example.invalid",
        employee_reference="EMP-OLD-001",
        password_hash=hash_password(pw),
        role=UserRole.LEGAL_ASSISTANT.value,
        is_active=False,
    )
    item = Inventory(
        id=uuid.uuid4(),
        sku="LEG-TEST-001",
        name="Legal Document Folder",
        description="Synthetic folder",
        category="Stationery",
        total_stock=50,
        reserved_stock=0,
    )
    db.add_all([admin, manager, lawyer_a, lawyer_b, inactive, item])
    db.commit()
    db.close()

    with TestClient(app) as client:
        yield {
            "client": client,
            "session_factory": session_factory,
            "redis": redis_double,
            "store": security_store,
            "password": pw,
            "admin": admin,
            "manager": manager,
            "lawyer_a": lawyer_a,
            "lawyer_b": lawyer_b,
            "inactive": inactive,
            "item": item,
            "token_for": lambda user: create_access_token(user_id=user.id, role=user.role)[0],
        }

    engine.dispose()
    get_settings.cache_clear()
    get_security_store.cache_clear()
