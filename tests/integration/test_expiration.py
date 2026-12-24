"""Integration tests for automatic reservation expiration and idempotent batch release."""

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.models.enums import OrderStatus, ReservationStatus
from app.models.inventory import Inventory
from app.models.order import Order
from app.models.reservation import Reservation
from app.services.reservation_service import ReservationService
from app.utils.datetime_utils import utc_now
from app.workers.expiry_tasks import process_expired_reservations_batch


def _create_reservation(
    session_factory: sessionmaker[Session],
    *,
    inventory_id: uuid.UUID,
    quantity: int,
    expires_delta_seconds: int,
) -> tuple[uuid.UUID, uuid.UUID]:
    session = session_factory()
    try:
        order = Order(
            order_reference=f"ORD-EXP-{uuid.uuid4().hex[:10]}",
            employee_reference="EMP-EXP",
            status=OrderStatus.PENDING.value,
        )
        session.add(order)
        session.commit()

        now = utc_now()
        service = ReservationService(db=session, ttl_seconds=900)
        res, _ = service.create_reservation(
            inventory_id=inventory_id,
            order_id=order.id,
            quantity=quantity,
            idempotency_key=f"exp-{uuid.uuid4().hex}",
            now=now,
        )
        row = session.get(Reservation, res.id)
        assert row is not None
        row.expires_at = now + timedelta(seconds=expires_delta_seconds)
        session.commit()
        return order.id, res.id
    finally:
        session.close()


def _create_inventory(session_factory: sessionmaker[Session], total_stock: int) -> uuid.UUID:
    session = session_factory()
    try:
        item = Inventory(
            sku=f"EXP-{uuid.uuid4().hex[:10]}",
            name="Expiring Asset",
            category="Stationery",
            total_stock=total_stock,
            reserved_stock=0,
        )
        session.add(item)
        session.commit()
        return item.id
    finally:
        session.close()


@pytest.mark.integration
def test_batch_expiration_releases_only_overdue_active_reservations(
    session_factory: sessionmaker[Session],
) -> None:
    inv_id = _create_inventory(session_factory, total_stock=30)

    # Two overdue active reservations (qty 4 + 6 = 10)
    ord_exp1, res_exp1 = _create_reservation(
        session_factory, inventory_id=inv_id, quantity=4, expires_delta_seconds=-120
    )
    ord_exp2, res_exp2 = _create_reservation(
        session_factory, inventory_id=inv_id, quantity=6, expires_delta_seconds=-10
    )
    # One active future reservation (qty 5)
    _ord_act, res_act = _create_reservation(
        session_factory, inventory_id=inv_id, quantity=5, expires_delta_seconds=600
    )
    # One confirmed reservation with past deadline (qty 3) - must be ignored
    _ord_conf, res_conf = _create_reservation(
        session_factory, inventory_id=inv_id, quantity=3, expires_delta_seconds=600
    )
    # One cancelled reservation with past deadline (qty 2) - must be ignored
    _ord_canc, res_canc = _create_reservation(
        session_factory, inventory_id=inv_id, quantity=2, expires_delta_seconds=600
    )

    prep = session_factory()
    try:
        svc = ReservationService(db=prep)
        svc.confirm_reservation(res_conf)
        svc.cancel_reservation(res_canc)
        past = utc_now() - timedelta(minutes=2)
        for rid in (res_conf, res_canc):
            r = prep.get(Reservation, rid)
            assert r is not None
            r.expires_at = past
        prep.commit()
    finally:
        prep.close()

    result1 = process_expired_reservations_batch(session_factory=session_factory, batch_size=100)
    assert result1 == {"processed_count": 2, "released_count": 2, "failed_count": 0}

    # Repeated execution must be a complete no-op
    result2 = process_expired_reservations_batch(session_factory=session_factory, batch_size=100)
    assert result2 == {"processed_count": 0, "released_count": 0, "failed_count": 0}

    verify = session_factory()
    try:
        item = verify.get(Inventory, inv_id)
        assert item is not None
        assert item.total_stock == 27  # 30 - 3 confirmed
        assert item.reserved_stock == 5  # only active future reservation
        assert item.available_stock == 22

        for oid, rid in ((ord_exp1, res_exp1), (ord_exp2, res_exp2)):
            assert verify.get(Order, oid).status == OrderStatus.EXPIRED.value  # type: ignore[union-attr]
            assert verify.get(Reservation, rid).status == ReservationStatus.EXPIRED.value  # type: ignore[union-attr]
        assert verify.get(Reservation, res_act).status == ReservationStatus.ACTIVE.value  # type: ignore[union-attr]
        assert verify.get(Reservation, res_conf).status == ReservationStatus.CONFIRMED.value  # type: ignore[union-attr]
        assert verify.get(Reservation, res_canc).status == ReservationStatus.CANCELLED.value  # type: ignore[union-attr]
    finally:
        verify.close()


@pytest.mark.integration
def test_multiple_workers_running_expiry_batch_concurrently_are_safe(
    session_factory: sessionmaker[Session],
) -> None:
    inv_id = _create_inventory(session_factory, total_stock=50)
    for _ in range(10):
        _create_reservation(
            session_factory, inventory_id=inv_id, quantity=3, expires_delta_seconds=-60
        )

    def run_worker(_: int) -> dict[str, int]:
        return process_expired_reservations_batch(session_factory=session_factory, batch_size=50)

    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(run_worker, range(4)))

    total_released = sum(r["released_count"] for r in results)
    total_failed = sum(r["failed_count"] for r in results)
    assert total_released == 10
    assert total_failed == 0

    verify: Session = session_factory()
    try:
        item = verify.get(Inventory, inv_id)
        assert item is not None
        assert item.total_stock == 50
        assert item.reserved_stock == 0
        assert item.available_stock == 50
    finally:
        verify.close()


@pytest.mark.integration
def test_batch_expiration_isolates_row_failures(
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inv_id = _create_inventory(session_factory, total_stock=20)
    _, bad_res_id = _create_reservation(
        session_factory, inventory_id=inv_id, quantity=4, expires_delta_seconds=-60
    )
    _, good_res_id = _create_reservation(
        session_factory, inventory_id=inv_id, quantity=5, expires_delta_seconds=-30
    )

    original = ReservationService.expire_reservation_by_id

    def flaky_expire(self: ReservationService, reservation_id: uuid.UUID, *, now=None) -> bool:
        if reservation_id == bad_res_id:
            raise RuntimeError("Simulated transient failure")
        return original(self, reservation_id, now=now)

    monkeypatch.setattr(ReservationService, "expire_reservation_by_id", flaky_expire)

    result = process_expired_reservations_batch(session_factory=session_factory, batch_size=100)
    assert result["processed_count"] == 2
    assert result["released_count"] == 1
    assert result["failed_count"] == 1

    verify = session_factory()
    try:
        item = verify.get(Inventory, inv_id)
        assert item is not None
        assert item.reserved_stock == 4  # bad one untouched, good one released
        assert verify.get(Reservation, bad_res_id).status == ReservationStatus.ACTIVE.value  # type: ignore[union-attr]
        assert verify.get(Reservation, good_res_id).status == ReservationStatus.EXPIRED.value  # type: ignore[union-attr]
    finally:
        verify.close()
