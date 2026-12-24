"""Pydantic schemas for order management endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class OrderCreate(BaseModel):
    """Payload to create a new employee order."""

    order_reference: str = Field(
        ...,
        min_length=1,
        max_length=100,
        examples=["ORD-2026-0001"],
        description="Unique business order reference.",
    )
    employee_reference: str = Field(
        ...,
        min_length=1,
        max_length=100,
        examples=["EMP-LEGAL-042"],
        description="Non-sensitive employee identifier.",
    )

    @field_validator("order_reference", "employee_reference")
    @classmethod
    def strip_text(cls, value: str) -> str:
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
    status: str
    created_at: datetime
    updated_at: datetime
