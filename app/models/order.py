"""Order ORM model."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Index, String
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
    )

    order_reference: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    employee_reference: Mapped[str] = mapped_column(String(100), nullable=False)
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
