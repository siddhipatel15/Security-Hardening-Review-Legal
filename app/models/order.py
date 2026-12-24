"""Order ORM model with server-side owner binding (LEX-002)."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import OrderStatus

if TYPE_CHECKING:
    from app.models.reservation import Reservation


class Order(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Represents an employee inventory order (one reservation per order in v1)."""

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING', 'RESERVED', 'CONFIRMED', 'CANCELLED', 'EXPIRED')",
            name="ck_orders_status_valid",
        ),
        Index("ix_orders_status", "status"),
        Index("ix_orders_employee_reference", "employee_reference"),
        Index("ix_orders_owner_user_id", "owner_user_id"),
    )

    order_reference: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    employee_reference: Mapped[str] = mapped_column(String(100), nullable=False)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=OrderStatus.PENDING.value,
        server_default=OrderStatus.PENDING.value,
    )

    reservation: Mapped[Reservation | None] = relationship(
        back_populates="order",
        uselist=False,
        passive_deletes="all",
    )
