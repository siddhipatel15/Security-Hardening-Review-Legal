"""Business logic for inventory management and concurrency-safe stock adjustments."""

from __future__ import annotations

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import (
    DuplicateSKU,
    InvalidQuantity,
    InvalidStockAdjustment,
    InventoryNotFound,
)
from app.core.logging import get_logger
from app.models.inventory import Inventory
from app.repositories.inventory_repository import InventoryRepository
from app.schemas.inventory import InventoryCreate, InventoryUpdate, StockAdjustmentRequest
from app.utils.datetime_utils import utc_now

logger = get_logger(__name__)


class InventoryService:
    """Manages inventory records with transactional row-locking for stock changes."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = InventoryRepository(db)

    def create_item(self, payload: InventoryCreate) -> Inventory:
        if payload.total_stock < 0:
            raise InvalidQuantity(message_key="validation.negative_stock")

        item = Inventory(
            sku=payload.sku,
            name=payload.name,
            description=payload.description,
            category=payload.category,
            total_stock=payload.total_stock,
            reserved_stock=0,
        )
        try:
            self.repo.add(item)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            logger.warning(
                "Duplicate SKU rejected",
                extra={
                    "operation": "create_inventory",
                    "outcome": "rejected",
                    "error_code": "DUPLICATE_SKU",
                },
            )
            raise DuplicateSKU(params={"sku": payload.sku}, details={"sku": payload.sku}) from exc

        logger.info(
            "Inventory item created",
            extra={
                "operation": "create_inventory",
                "inventory_id": item.id,
                "outcome": "created",
            },
        )
        return item

    def get_item(self, inventory_id: uuid.UUID) -> Inventory:
        item = self.repo.get_by_id(inventory_id)
        if item is None:
            raise InventoryNotFound(details={"inventory_id": str(inventory_id)})
        return item

    def list_items(
        self,
        *,
        page: int,
        page_size: int,
        search: str | None = None,
        category: str | None = None,
    ) -> tuple[list[Inventory], int]:
        return self.repo.list_items(
            page=page,
            page_size=page_size,
            search=search,
            category=category,
        )

    def update_item(self, inventory_id: uuid.UUID, payload: InventoryUpdate) -> Inventory:
        item = self.repo.get_by_id_for_update(inventory_id)
        if item is None:
            self.db.rollback()
            raise InventoryNotFound(details={"inventory_id": str(inventory_id)})

        if payload.name is not None:
            item.name = payload.name
        if "description" in payload.model_fields_set:
            item.description = payload.description
        if payload.category is not None:
            item.category = payload.category
        item.updated_at = utc_now()

        self.db.commit()
        logger.info(
            "Inventory item updated",
            extra={
                "operation": "update_inventory",
                "inventory_id": item.id,
                "outcome": "updated",
            },
        )
        return item

    def adjust_stock(
        self,
        inventory_id: uuid.UUID,
        payload: StockAdjustmentRequest,
    ) -> Inventory:
        """Adjust total_stock under a PostgreSQL FOR UPDATE lock."""
        try:
            item = self.repo.get_by_id_for_update(inventory_id)
            if item is None:
                self.db.rollback()
                raise InventoryNotFound(details={"inventory_id": str(inventory_id)})

            target_total = (
                payload.total_stock
                if payload.total_stock is not None
                else item.total_stock + int(payload.delta or 0)
            )

            if target_total < 0:
                self.db.rollback()
                raise InvalidQuantity(
                    message_key="validation.negative_stock",
                    details={"target_stock": target_total},
                )

            if target_total < item.reserved_stock:
                reserved = item.reserved_stock
                self.db.rollback()
                logger.warning(
                    "Stock adjustment below reserved stock rejected",
                    extra={
                        "operation": "adjust_stock",
                        "inventory_id": inventory_id,
                        "outcome": "rejected",
                        "error_code": "INVALID_STOCK_ADJUSTMENT",
                    },
                )
                raise InvalidStockAdjustment(
                    params={"target_stock": target_total, "reserved_stock": reserved},
                    details={"target_stock": target_total, "reserved_stock": reserved},
                )

            item.total_stock = target_total
            item.updated_at = utc_now()
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        logger.info(
            "Inventory stock adjusted",
            extra={
                "operation": "adjust_stock",
                "inventory_id": item.id,
                "outcome": "adjusted",
            },
        )
        return item
