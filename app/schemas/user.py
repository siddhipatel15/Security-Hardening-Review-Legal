"""Pydantic schemas for user management endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.security.password_hashing import validate_password_policy
from app.security.permissions import UserRole


class UserCreate(BaseModel):
    """Admin-only payload to provision a new law firm user account."""

    full_name: str = Field(..., min_length=2, max_length=150)
    email: str = Field(..., min_length=3, max_length=255)
    employee_reference: str = Field(..., min_length=2, max_length=100)
    password: str = Field(..., min_length=12, max_length=128)
    role: UserRole = Field(default=UserRole.LEGAL_ASSISTANT)

    @field_validator("full_name", "employee_reference")
    @classmethod
    def strip_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be blank")
        return stripped

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if "@" not in normalized or " " in normalized:
            raise ValueError("Invalid email format")
        return normalized

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, value: str) -> str:
        validate_password_policy(value)
        return value


class UserUpdate(BaseModel):
    """Admin-only payload to update user role, name, or active status."""

    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    role: UserRole | None = None
    is_active: bool | None = None

    @field_validator("full_name")
    @classmethod
    def strip_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be blank")
        return stripped


class UserResponse(BaseModel):
    """Publicly safe user representation (never includes password_hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    email: str
    employee_reference: str
    role: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
