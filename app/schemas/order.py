"""Pydantic schemas for order management endpoints (owner-bound, LEX-002)."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class OrderCreate(BaseModel):
    """Payload to create a new employee order.

    employee_reference is derived server-side from the authenticated user unless
    a privileged role explicitly specifies one.
    """

    order_reference: str = Field(
        ...,
        min_length=1,
        max_length=100,
        examples=["ORD-2026-0001"],
        description="Unique business order reference.",
    )
    employee_reference: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
        examples=["EMP-LEGAL-042"],
        description="Optional for privileged roles only; regular users are bound to their own.",
    )

    @field_validator("order_reference")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be blank")
        return stripped

    @field_validator("employee_reference")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be blank")
        return stripped


class OrderResponse(BaseModel):
    """Serialized order representation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_reference: str
    employee_reference: str
    owner_user_id: uuid.UUID | None
    status: str
    created_at: datetime
    updated_at: datetime
