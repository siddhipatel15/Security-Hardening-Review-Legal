"""Inventory ORM model."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.reservation import Reservation


class Inventory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Represents a physical inventory SKU managed by the corporate law firm."""

    __tablename__ = "inventory"
    __table_args__ = (
        CheckConstraint("total_stock >= 0", name="ck_inventory_total_stock_non_negative"),
        CheckConstraint("reserved_stock >= 0", name="ck_inventory_reserved_stock_non_negative"),
        CheckConstraint(
            "reserved_stock <= total_stock",
            name="ck_inventory_reserved_lte_total",
        ),
        Index("ix_inventory_name", "name"),
        Index("ix_inventory_category", "category"),
    )

    sku: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    total_stock: Mapped[int] = mapped_column(Integer, nullable=False)
    reserved_stock: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    reservations: Mapped[list[Reservation]] = relationship(
        back_populates="inventory",
        passive_deletes="all",
    )

    @property
    def available_stock(self) -> int:
        """Derived stock available for new reservations."""
        return self.total_stock - self.reserved_stock
