"""Shared FastAPI dependency providers."""

from __future__ import annotations

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.services.inventory_service import InventoryService
from app.services.order_service import OrderService
from app.services.reservation_service import ReservationService


def get_language(request: Request) -> str:
    """Return the negotiated response language attached by middleware."""
    return getattr(request.state, "language", get_settings().default_language)


def get_inventory_service(db: Session = Depends(get_db)) -> InventoryService:
    """Provide an InventoryService bound to the current request session."""
    return InventoryService(db)


def get_order_service(db: Session = Depends(get_db)) -> OrderService:
    """Provide an OrderService bound to the current request session."""
    return OrderService(db)


def get_reservation_service(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReservationService:
    """Provide a ReservationService bound to the current request session."""
    return ReservationService(
        db=db,
        ttl_seconds=settings.reservation_ttl_seconds,
        max_retries=settings.max_lock_retries,
        retry_base_delay_seconds=settings.retry_base_delay_seconds,
    )
