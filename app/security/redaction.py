"""Sensitive data redaction helpers for structured security logging (LEX-009)."""

from __future__ import annotations

import re
from typing import Any

_REDACTED = "[REDACTED]"

_SENSITIVE_KEY_NAMES = frozenset(
    {
        "password",
        "passwd",
        "password_hash",
        "secret",
        "jwt_secret_key",
        "token",
        "access_token",
        "refresh_token",
        "authorization",
        "cookie",
        "set-cookie",
        "api_key",
        "apikey",
        "database_url",
        "redis_url",
        "celery_broker_url",
        "metrics_bearer_token",
    }
)

_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Bearer / JWT tokens
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9\-._~+/]+=*"), f"Bearer {_REDACTED}"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"), _REDACTED),
    # Database / Redis URLs with embedded credentials
    (
        re.compile(r"(?i)(postgres(?:ql)?(?:\+\w+)?|redis|rediss)://[^:\s]+:[^@\s]+@"),
        r"\1://[REDACTED]:[REDACTED]@",
    ),
    # Inline password/secret/token key-value pairs
    (
        re.compile(
            r"(?i)(password|passwd|secret|token|authorization|api_key)\s*[:=]\s*['\"]?[^\s,'\";}]+"
        ),
        rf"\1={_REDACTED}",
    ),
]


def redact_text(value: str) -> str:
    """Redact credentials, JWT tokens, and DSN passwords from free-form text."""
    result = value
    for pattern, replacement in _PATTERNS:
        result = pattern.sub(replacement, result)
    return result


def sanitize_metadata(data: dict[str, Any] | None) -> dict[str, Any]:
    """Recursively redact sensitive keys and string patterns in audit/log dicts."""
    if not data:
        return {}
    sanitized: dict[str, Any] = {}
    for key, value in data.items():
        if key.lower() in _SENSITIVE_KEY_NAMES:
            sanitized[key] = _REDACTED
        elif isinstance(value, dict):
            sanitized[key] = sanitize_metadata(value)
        elif isinstance(value, list):
            sanitized[key] = [
                redact_text(item) if isinstance(item, str) else item for item in value
            ]
        elif isinstance(value, str):
            sanitized[key] = redact_text(value)
        else:
            sanitized[key] = value
    return sanitized
