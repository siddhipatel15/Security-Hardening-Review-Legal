"""Database access repository for orders with owner scoping (LEX-002)."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.order import Order


class OrderRepository:
    """Encapsulates SQLAlchemy queries for the orders table."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, order: Order) -> Order:
        self.db.add(order)
        self.db.flush()
        return order

    def get_by_id(self, order_id: uuid.UUID) -> Order | None:
        stmt = select(Order).where(Order.id == order_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_id_for_update(self, order_id: uuid.UUID) -> Order | None:
        """Acquire a PostgreSQL row-level FOR UPDATE lock on an order row."""
        stmt = (
            select(Order)
            .where(Order.id == order_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_reference(self, order_reference: str) -> Order | None:
        stmt = select(Order).where(Order.order_reference == order_reference)
        return self.db.execute(stmt).scalar_one_or_none()

    def list_orders(
        self,
        *,
        page: int,
        page_size: int,
        status: str | None = None,
        employee_reference: str | None = None,
        owner_user_id: uuid.UUID | None = None,
    ) -> tuple[list[Order], int]:
        filters = []
        if status:
            filters.append(Order.status == status.strip().upper())
        if employee_reference:
            filters.append(Order.employee_reference == employee_reference.strip())
        if owner_user_id is not None:
            filters.append(Order.owner_user_id == owner_user_id)

        count_stmt = select(func.count(Order.id))
        items_stmt = select(Order)
        if filters:
            count_stmt = count_stmt.where(*filters)
            items_stmt = items_stmt.where(*filters)

        total = int(self.db.execute(count_stmt).scalar_one())
        offset = (page - 1) * page_size
        items_stmt = items_stmt.order_by(Order.created_at.desc(), Order.id.asc())
        items_stmt = items_stmt.offset(offset).limit(page_size)
        items = list(self.db.execute(items_stmt).scalars().all())
        return items, total
