"""Regression test for LEX-005: Secret validation & Argon2id password hashing."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.security.password_hashing import hash_password, validate_password_policy, verify_password


def test_production_rejects_weak_or_placeholder_secrets() -> None:
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            database_url="postgresql+psycopg://app:StrongPass99!@db:5432/lexshield",
            jwt_secret_key="change_me_to_something_longer_than_32_characters",
            hsts_enabled=True,
        )
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            database_url="postgresql+psycopg://app:StrongPass99!@db:5432/lexshield",
            jwt_secret_key="short",
            hsts_enabled=True,
        )
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            database_url="postgresql+psycopg://app:change_me@db:5432/lexshield",
            jwt_secret_key="x9K2mP7qR4tW8yB1nC5vZ3jL6hF0dS2aE4uI",
            hsts_enabled=True,
        )


def test_argon2id_hashing_and_password_policy() -> None:
    hashed = hash_password("StrongLegal#2026!")
    assert hashed.startswith("$argon2id$")
    assert verify_password("StrongLegal#2026!", hashed) is True
    assert verify_password("WrongPassword#2026!", hashed) is False
    with pytest.raises(ValueError):
        validate_password_policy("weak")
