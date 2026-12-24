"""Argon2id password hashing and policy validation (LEX-001, LEX-005)."""

from __future__ import annotations

import re

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings

_UPPER_RE = re.compile(r"[A-Z]")
_LOWER_RE = re.compile(r"[a-z]")
_DIGIT_RE = re.compile(r"\d")
_SPECIAL_RE = re.compile(r"[^A-Za-z0-9]")


def get_password_hasher() -> PasswordHasher:
    """Construct an Argon2id PasswordHasher configured from settings."""
    settings = get_settings()
    return PasswordHasher(
        time_cost=settings.argon2_time_cost,
        memory_cost=settings.argon2_memory_cost_kib,
        parallelism=settings.argon2_parallelism,
        hash_len=32,
        salt_len=16,
    )


def validate_password_policy(password: str) -> None:
    """Enforce baseline password strength and bounded input length."""
    max_len = get_settings().max_password_length
    if len(password) < 12:
        raise ValueError("Password must be at least 12 characters long")
    if len(password) > max_len:
        raise ValueError(f"Password must not exceed {max_len} characters")
    if not (
        _UPPER_RE.search(password)
        and _LOWER_RE.search(password)
        and _DIGIT_RE.search(password)
        and _SPECIAL_RE.search(password)
    ):
        raise ValueError(
            "Password must include uppercase, lowercase, digit, and special characters"
        )


def hash_password(password: str) -> str:
    """Hash a password with Argon2id after checking maximum length."""
    max_len = get_settings().max_password_length
    if len(password) > max_len:
        raise ValueError(f"Password must not exceed {max_len} characters")
    return get_password_hasher().hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash safely."""
    max_len = get_settings().max_password_length
    if not password or len(password) > max_len or not password_hash:
        return False
    try:
        return get_password_hasher().verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    """Return True if an existing hash uses outdated Argon2id parameters."""
    try:
        return get_password_hasher().check_needs_rehash(password_hash)
    except InvalidHashError:
        return True
