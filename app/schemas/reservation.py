"""Pydantic schemas for inventory reservation endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, computed_field


class ReservationCreate(BaseModel):
    """Payload to reserve inventory against a pending order."""

    order_id: uuid.UUID = Field(..., description="Identifier of the order requesting stock.")
    inventory_id: uuid.UUID = Field(..., description="Identifier of the inventory item to reserve.")
    quantity: int = Field(
        ...,
        gt=0,
        examples=[5],
        description="Quantity to reserve (must be greater than zero).",
    )


class ReservationResponse(BaseModel):
    """Serialized reservation representation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_id: uuid.UUID
    inventory_id: uuid.UUID
    quantity: int
    status: str
    idempotency_key: str
    expires_at: datetime
    confirmed_at: datetime | None
    cancelled_at: datetime | None
    expired_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def reservation_id(self) -> uuid.UUID:
        return self.id
