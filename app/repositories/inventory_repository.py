"""Database access repository for inventory items (escaped ILIKE wildcards, LEX-008)."""

from __future__ import annotations

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.inventory import Inventory


def escape_like_pattern(value: str) -> str:
    """Escape SQL LIKE/ILIKE metacharacters so user input matches literally."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class InventoryRepository:
    """Encapsulates SQLAlchemy queries for the inventory table."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, item: Inventory) -> Inventory:
        self.db.add(item)
        self.db.flush()
        return item

    def get_by_id(self, inventory_id: uuid.UUID) -> Inventory | None:
        stmt = select(Inventory).where(Inventory.id == inventory_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_id_for_update(self, inventory_id: uuid.UUID) -> Inventory | None:
        """Acquire a PostgreSQL row-level FOR UPDATE lock on an inventory row."""
        stmt = (
            select(Inventory)
            .where(Inventory.id == inventory_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_sku(self, sku: str) -> Inventory | None:
        stmt = select(Inventory).where(Inventory.sku == sku)
        return self.db.execute(stmt).scalar_one_or_none()

    def list_items(
        self,
        *,
        page: int,
        page_size: int,
        search: str | None = None,
        category: str | None = None,
    ) -> tuple[list[Inventory], int]:
        filters = []
        if search:
            escaped = escape_like_pattern(search.strip())
            pattern = f"%{escaped}%"
            filters.append(
                or_(
                    Inventory.sku.ilike(pattern, escape="\\"),
                    Inventory.name.ilike(pattern, escape="\\"),
                )
            )
        if category:
            filters.append(Inventory.category == category.strip())

        count_stmt = select(func.count(Inventory.id))
        items_stmt = select(Inventory)
        if filters:
            count_stmt = count_stmt.where(*filters)
            items_stmt = items_stmt.where(*filters)

        total = int(self.db.execute(count_stmt).scalar_one())
        offset = (page - 1) * page_size
        items_stmt = items_stmt.order_by(Inventory.created_at.desc(), Inventory.sku.asc())
        items_stmt = items_stmt.offset(offset).limit(page_size)
        items = list(self.db.execute(items_stmt).scalars().all())
        return items, total
