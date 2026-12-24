"""Business logic for employee order management with owner binding (LEX-002)."""

from __future__ import annotations

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import DuplicateOrderReference, OrderNotFound, PermissionDenied
from app.core.logging import get_logger
from app.models.enums import OrderStatus
from app.models.order import Order
from app.models.user import User
from app.repositories.order_repository import OrderRepository
from app.schemas.order import OrderCreate
from app.security.permissions import is_privileged_role

logger = get_logger(__name__)


class OrderService:
    """Manages order creation and ownership-scoped retrieval."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = OrderRepository(db)

    def create_order(self, payload: OrderCreate, *, actor: User | None = None) -> Order:
        if actor is not None:
            if is_privileged_role(actor.role) and payload.employee_reference:
                employee_ref = payload.employee_reference
            else:
                employee_ref = actor.employee_reference
            owner_id = actor.id
        else:
            employee_ref = payload.employee_reference or ""
            owner_id = None

        order = Order(
            order_reference=payload.order_reference,
            employee_reference=employee_ref,
            owner_user_id=owner_id,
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
                "actor_id": str(owner_id) if owner_id else None,
                "outcome": "created",
            },
        )
        return order

    def get_order(self, order_id: uuid.UUID, *, actor: User | None = None) -> Order:
        order = self.repo.get_by_id(order_id)
        if order is None:
            raise OrderNotFound(details={"order_id": str(order_id)})
        if (
            actor is not None
            and not is_privileged_role(actor.role)
            and order.owner_user_id != actor.id
        ):
            raise PermissionDenied(details={"resource": "order"})
        return order

    def list_orders(
        self,
        *,
        page: int,
        page_size: int,
        status: str | None = None,
        employee_reference: str | None = None,
        actor: User | None = None,
    ) -> tuple[list[Order], int]:
        owner_filter: uuid.UUID | None = None
        ref_filter = employee_reference
        if actor is not None and not is_privileged_role(actor.role):
            owner_filter = actor.id
            ref_filter = None
        return self.repo.list_orders(
            page=page,
            page_size=page_size,
            status=status,
            employee_reference=ref_filter,
            owner_user_id=owner_filter,
        )
