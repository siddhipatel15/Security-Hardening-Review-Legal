"""Business logic for employee order management."""

from __future__ import annotations

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import DuplicateOrderReference, OrderNotFound
from app.core.logging import get_logger
from app.models.enums import OrderStatus
from app.models.order import Order
from app.repositories.order_repository import OrderRepository
from app.schemas.order import OrderCreate

logger = get_logger(__name__)


class OrderService:
    """Manages order creation and retrieval."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = OrderRepository(db)

    def create_order(self, payload: OrderCreate) -> Order:
        order = Order(
            order_reference=payload.order_reference,
            employee_reference=payload.employee_reference,
            status=OrderStatus.PENDING.value,
        )
        try:
            self.repo.add(order)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            logger.warning(
                "Duplicate order reference rejected",
                extra={
                    "operation": "create_order",
                    "outcome": "rejected",
                    "error_code": "DUPLICATE_ORDER_REFERENCE",
                },
            )
            raise DuplicateOrderReference(
                params={"order_reference": payload.order_reference},
                details={"order_reference": payload.order_reference},
            ) from exc

        logger.info(
            "Order created",
            extra={
                "operation": "create_order",
                "order_id": order.id,
                "outcome": "created",
            },
        )
        return order

    def get_order(self, order_id: uuid.UUID) -> Order:
        order = self.repo.get_by_id(order_id)
        if order is None:
            raise OrderNotFound(details={"order_id": str(order_id)})
        return order

    def list_orders(
        self,
        *,
        page: int,
        page_size: int,
        status: str | None = None,
        employee_reference: str | None = None,
    ) -> tuple[list[Order], int]:
        return self.repo.list_orders(
            page=page,
            page_size=page_size,
            status=status,
            employee_reference=employee_reference,
        )
