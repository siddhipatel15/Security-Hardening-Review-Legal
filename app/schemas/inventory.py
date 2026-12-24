"""Pydantic schemas for inventory management endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class InventoryCreate(BaseModel):
    """Payload to create a new inventory SKU."""

    sku: str = Field(
        ...,
        min_length=1,
        max_length=64,
        examples=["LEG-001"],
        description="Unique stock keeping unit identifier.",
    )
    name: str = Field(
        ...,
        min_length=1,
        max_length=255,
        examples=["Legal Document Folder"],
    )
    description: str | None = Field(
        default=None,
        max_length=2000,
        examples=["Heavy-duty A4 legal document folder for client case files."],
    )
    category: str = Field(
        ...,
        min_length=1,
        max_length=100,
        examples=["Stationery"],
    )
    total_stock: int = Field(
        ...,
        ge=0,
        examples=[100],
        description="Initial physical quantity on hand (must be >= 0).",
    )

    @field_validator("sku", "name", "category")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be blank")
        return stripped


class InventoryUpdate(BaseModel):
    """Payload to update descriptive inventory fields (stock uses adjust-stock)."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    category: str | None = Field(default=None, min_length=1, max_length=100)

    @field_validator("name", "category")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be blank")
        return stripped


class StockAdjustmentRequest(BaseModel):
    """Payload to safely adjust inventory total stock using either delta or target total."""

    delta: int | None = Field(
        default=None,
        examples=[25],
        description="Relative change in total stock (positive to add, negative to remove).",
    )
    total_stock: int | None = Field(
        default=None,
        ge=0,
        examples=[125],
        description="Absolute new total stock value (must be >= reserved_stock).",
    )

    @model_validator(mode="after")
    def validate_exactly_one_mode(self) -> StockAdjustmentRequest:
        if (self.delta is None) == (self.total_stock is None):
            raise ValueError("Provide exactly one of 'delta' or 'total_stock'")
        return self


class InventoryResponse(BaseModel):
    """Serialized inventory representation with computed available_stock."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sku: str
    name: str
    description: str | None
    category: str
    total_stock: int
    reserved_stock: int
    available_stock: int
    created_at: datetime
    updated_at: datetime
