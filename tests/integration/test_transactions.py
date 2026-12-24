"""Integration tests proving atomic rollback when failures occur mid-transaction."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.models.enums import OrderStatus
from app.models.inventory import Inventory
from app.models.order import Order
from app.models.reservation import Reservation
from app.repositories.reservation_repository import ReservationRepository
from app.services.reservation_service import ReservationService


@pytest.mark.integration
def test_reservation_failure_after_stock_update_rolls_back_completely(
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    setup = session_factory()
    try:
        item = Inventory(
            sku=f"TXN-{uuid.uuid4().hex[:8]}",
            name="Transaction Test Asset",
            category="Equipment",
            total_stock=10,
            reserved_stock=0,
        )
        order = Order(
            order_reference=f"ORD-TXN-{uuid.uuid4().hex[:8]}",
            employee_reference="EMP-TXN",
            status=OrderStatus.PENDING.value,
        )
        setup.add_all([item, order])
        setup.commit()
        inv_id, order_id = item.id, order.id
    finally:
        setup.close()

    def failing_add(self: ReservationRepository, reservation: Reservation) -> Reservation:
        raise RuntimeError("Simulated crash before persisting reservation")

    monkeypatch.setattr(ReservationRepository, "add", failing_add)

    session = session_factory()
    try:
        with pytest.raises(RuntimeError, match="Simulated crash"):
            ReservationService(db=session).create_reservation(
                inventory_id=inv_id,
                order_id=order_id,
                quantity=5,
                idempotency_key=f"txn-fail-{uuid.uuid4().hex}",
            )
    finally:
        session.close()

    verify = session_factory()
    try:
        refreshed_item = verify.get(Inventory, inv_id)
        refreshed_order = verify.get(Order, order_id)
        assert refreshed_item is not None and refreshed_order is not None
        assert refreshed_item.total_stock == 10
        assert refreshed_item.reserved_stock == 0
        assert refreshed_order.status == OrderStatus.PENDING.value
        assert verify.query(Reservation).filter_by(order_id=order_id).count() == 0
    finally:
        verify.close()
